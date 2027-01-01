import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { SeriesPlaylist } from './series-playlist';
import { GetSeriesVideosDocument } from '@core/graphql/generated/graphql';
import { ThumbnailService } from '@shared/video/thumbnail.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { FakeThumbnails, fakeBlobUrls } from '@testing/thumbnail-fixtures';

const tick = () => new Promise<void>(resolve => setTimeout(resolve));
const member = (id: string, seriesOrder: number | null, overrides: { duration?: number; isLocked?: boolean } = {}) =>
  ({ __typename: 'Video', id, name: id, seriesOrder, thumbnail: null, duration: 60, isLocked: false, ...overrides });

describe('SeriesPlaylist', () => {
  let fixture: ComponentFixture<SeriesPlaylist>;
  let apollo: ApolloTestingController;
  let thumbnails: FakeThumbnails;
  let blobs: ReturnType<typeof fakeBlobUrls>;
  let scrolledTo: string[];

  async function showPlaylist(seriesName: string | null, currentVideoId = 'v2') {
    blobs = fakeBlobUrls();
    thumbnails = new FakeThumbnails();
    scrolledTo = [];
    Element.prototype.scrollIntoView = function (this: Element) {
      scrolledTo.push(this.textContent!.replace(/\s+/g, ' ').trim());
    };
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [provideRouter([]), { provide: ThumbnailService, useValue: thumbnails }],
    });
    apollo = apolloAsInTheApp();
    fixture = TestBed.createComponent(SeriesPlaylist);
    fixture.componentRef.setInput('seriesName', seriesName);
    fixture.componentRef.setInput('currentVideoId', currentVideoId);
    await settle();
  }

  afterEach(() => {
    delete (Element.prototype as Partial<Element>).scrollIntoView;
  });

  async function settle() {
    await tick();
    await fixture.whenStable();
    await tick();
  }

  async function answer(series: string, ...members: ReturnType<typeof member>[]) {
    const [op, ...others] = apollo.match(GetSeriesVideosDocument).filter(op => op.operation.variables['name'] === series);
    expect(others).toHaveLength(0);
    op.flushData({ getSeriesVideos: members });
    await settle();
  }

  const element = () => fixture.nativeElement as HTMLElement;
  const text = () => element().textContent!.replace(/\s+/g, ' ').trim();
  const entries = () => [...element().querySelectorAll('li')];
  const entry = (id: string) => entries().find(li => li.querySelector('img')!.getAttribute('alt') === id)!;
  /** "order. name" per entry, as the user reads it. */
  const listed = () => entries().map(li => li.querySelector('a')!.lastElementChild!.textContent!.trim())
    .map((name, i) => `${entries()[i].querySelector('span')!.textContent!.trim()} ${name}`);
  const isLoading = () => !!element().querySelector('mat-progress-spinner');

  it('shows nothing when the video is in no series', async () => {
    /*
      Given the video is in no series
      Then the playlist shows nothing and asks for no series
    */
    await showPlaylist(null);

    expect(text()).toBe('');
    apollo.verify();
  });

  it('lists the series with the current video highlighted and scrolled into view', async () => {
    /*
      Given the video "v2" is in series "Saga"
      Then the playlist shows "Saga" and is loading
      When the series arrives holding "v1" (1:05) and "v2", ordered 1 and 2
      Then it lists "1. v1" and "2. v2", with "v2" highlighted and scrolled into view
      And each entry links to its video page
    */
    await showPlaylist('Saga', 'v2');
    expect(text()).toContain('Saga');
    expect(isLoading()).toBe(true);

    await answer('Saga', member('v1', 1, { duration: 65 }), member('v2', 2));

    expect(listed()).toEqual(['1. v1', '2. v2']);
    expect(entry('v1').textContent).toContain('1:05');
    expect(entries().map(li => li.classList.contains('bg-blue-100'))).toEqual([false, true]);
    expect(scrolledTo.at(-1)).toContain('v2');
    expect(entries().map(li => li.querySelector('a')!.getAttribute('href'))).toEqual(['/video/v1', '/video/v2']);
  });

  it('says when the series failed to load or holds nothing', async () => {
    /*
      Given the video is in series "Saga"
      When the series fails to load
      Then the playlist says "Failed to load series"
      Given instead the series "Empty" holds no videos
      Then the playlist says "No videos in this series."
    */
    await showPlaylist('Saga');
    apollo.expectOne(GetSeriesVideosDocument).networkError(new Error('down'));
    await settle();
    expect(text()).toContain('Failed to load series');

    fixture.componentRef.setInput('seriesName', 'Empty');
    await settle();
    await answer('Empty');
    expect(text()).toContain('No videos in this series.');
  });

  it('lists a video a migration holds like any other', async () => {
    /*
      Given series "Saga" holds video "busy" that a migration holds
      Then the entry of "busy" links to "/video/busy"
      And it shows no migration spinner and no migration hint
    */
    await showPlaylist('Saga');
    await answer('Saga', member('v1', 1), member('busy', 2, { isLocked: true }));

    const busy = entry('busy');
    expect(busy.querySelector('a')!.getAttribute('href')).toBe('/video/busy');
    expect(busy.querySelector('mat-icon')).toBeNull();
    expect(busy.querySelector('[title*="migrated"]')).toBeNull();
  });

  it('reloads in place when one of its videos changes', async () => {
    /*
      Given series "Saga" holding "v1" and "v2" is listed, for current video "v2"
      When another video "x" is updated
      Then the series is not asked for again
      When "v1" is updated
      Then the series is asked for again, and the list stays on screen while it loads
      When the series arrives in a new order
      Then the new order is listed
    */
    await showPlaylist('Saga', 'v2');
    await answer('Saga', member('v1', 1), member('v2', 2));
    const events = TestBed.inject(VideoUpdateEventService);

    events.emitUpdated(['x']);
    await settle();
    apollo.verify();

    events.emitUpdated(['v1']);
    await settle();
    expect(isLoading()).toBe(false);
    expect(listed()).toEqual(['1. v1', '2. v2']);

    await answer('Saga', member('v2', 1), member('v1', 2));
    expect(listed()).toEqual(['1. v2', '2. v1']);
  });

  it('reloads when videos it does not list yet join its series', async () => {
    /*
      Given series "Saga" holding "v1" and "v2" is listed, for current video "v2"
      When "v3" and "v4" are updated and series "Epic" changed
      Then the series is not asked for again
      When "v3" and "v4" are updated and series "Saga" changed
      Then the series is asked for again
      When it arrives holding "v1", "v2", "v3" and "v4"
      Then all four are listed
    */
    await showPlaylist('Saga', 'v2');
    await answer('Saga', member('v1', 1), member('v2', 2));
    const events = TestBed.inject(VideoUpdateEventService);

    events.emitUpdated(['v3', 'v4'], ['Epic']);
    await settle();
    apollo.verify();

    events.emitUpdated(['v3', 'v4'], ['Saga']);
    await settle();
    await answer('Saga', member('v1', 1), member('v2', 2), member('v3', 3), member('v4', 4));

    expect(listed()).toEqual(['1. v1', '2. v2', '3. v3', '4. v4']);
  });

  it('shows the thumbnails of its videos and releases them when it goes away', async () => {
    /*
      Given series "Saga" holding "v1" and "v2" is listed
      When the thumbnail of "v1" arrives
      Then "v1" shows it and "v2" the default icon
      When the playlist is destroyed
      Then the thumbnail of "v1" is released
    */
    await showPlaylist('Saga');
    await answer('Saga', member('v1', 1), member('v2', 2));

    thumbnails.arrive('v1');
    await settle();
    expect(['v1', 'v2'].map(id => entry(id).querySelector('img')!.getAttribute('src'))).toEqual(['blob:1', '/videoicon.png']);

    fixture.destroy();
    expect(blobs.revoked).toEqual(['blob:1']);
  });
});
