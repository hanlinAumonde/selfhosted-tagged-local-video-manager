import { Component } from '@angular/core';
import { Location } from '@angular/common';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { LibraryList } from './library-list';
import { MyLovedVideosDocument, MyViewHistoryDocument } from '../../../core/graphql/generated/graphql';
import { HttpClientService } from '../../../services/Http-client-service/Http-client.service';
import { VideoUpdateEventService } from '../../../services/video-update-event-service/video-update-event.service';
import { SearchedVideo } from '../../../shared/models/GQL-result.model';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { FakeThumbnails, fakeBlobUrls } from '../../../../testing/thumbnail-fixtures';
import { aSearchedVideo } from '../../../../testing/video-fixtures';

const tick = () => new Promise<void>(resolve => setTimeout(resolve));

@Component({ template: '' })
class Blank {}

const LISTS = [
  { list: 'loved', document: MyLovedVideosDocument, field: 'myLovedVideos', heading: 'Loved videos', empty: 'You have not loved any video yet' },
  { list: 'history', document: MyViewHistoryDocument, field: 'myViewHistory', heading: 'Watch history', empty: 'You have not watched any video yet' },
] as const;

describe.each(LISTS)('LibraryList ($list)', ({ list, document, field, heading, empty }) => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;
  let router: Router;

  async function open(url: string) {
    fakeBlobUrls();
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: `me/${list}`, component: LibraryList, data: { list } },
          { path: '**', component: Blank },
        ]),
        { provide: HttpClientService, useValue: new FakeThumbnails() },
      ],
    });
    apollo = apolloAsInTheApp();
    router = TestBed.inject(Router);
    // As the app does on start: without it the router ignores the back button.
    router.setUpLocationChangeListener();
    harness = await RouterTestingHarness.create(url);
    await settle();
  }

  afterEach(() => {
    apollo.verify();
    sessionStorage.clear();
    localStorage.clear();
  });

  async function settle() {
    await tick();
    harness.detectChanges();
    await harness.fixture.whenStable();
  }

  /** Answers the pending request with `videos` as page `page` of a list `totalCount` long. */
  async function answer(videos: SearchedVideo[], { page = 1, totalCount = videos.length } = {}) {
    const op = apollo.expectOne(document);
    op.flushData({
      [field]: {
        __typename: 'VideoSearchResult',
        pagination: { __typename: 'Pagination', size: 20, totalCount, currentPageNumber: page },
        videos,
      },
    });
    await settle();
    return op.operation.variables;
  }

  const element = () => harness.routeNativeElement as HTMLElement;
  const cards = () =>
    [...element().querySelectorAll('app-video-card')].map(card => card.querySelector('p.font-semibold')?.textContent!.trim());
  const pageButtons = () => [...element().querySelectorAll<HTMLButtonElement>('app-pagination button')];

  it('asks for the page in the URL and shows its videos as cards', async () => {
    /*
      Given the page is opened with ?page=2
      Then the request asks for page 2
      When the backend answers two videos of a 25-long list
      Then the heading is shown, with both videos as cards
      And the paginator offers 2 pages
    */
    await open(`/me/${list}?page=2`);

    const variables = await answer([aSearchedVideo({ id: 'v1', name: 'Cats' }), aSearchedVideo({ id: 'v2', name: 'Dogs' })], { page: 2, totalCount: 25 });

    expect(variables).toEqual({ input: { page: 2 } });
    expect(element().querySelector('h2')!.textContent!.trim()).toBe(heading);
    expect(cards()).toEqual(['Cats', 'Dogs']);
    expect(pageButtons().map(b => b.textContent!.trim()).filter(t => /^\d+$/.test(t))).toEqual(['1', '2']);
  });

  it('starts on page 1 when the URL names none, or nonsense', async () => {
    /*
      Given the page is opened with ?page=abc
      Then the request asks for page 1
    */
    await open(`/me/${list}?page=abc`);

    expect(await answer([])).toEqual({ input: { page: 1 } });
  });

  it('turns the page through the URL', async () => {
    /*
      Given page 1 of a 25-long list is shown
      When the user clicks page 2
      Then the URL says ?page=2
      And page 2 is asked for
    */
    await open(`/me/${list}`);
    await answer([aSearchedVideo({ id: 'v1' })], { totalCount: 25 });

    pageButtons().find(b => b.textContent!.trim() === '2')!.click();
    await settle();

    expect(router.url).toBe(`/me/${list}?page=2`);
    expect(await answer([aSearchedVideo({ id: 'v21' })], { page: 2, totalCount: 25 })).toEqual({ input: { page: 2 } });
  });

  it('says so when the list is empty', async () => {
    /*
      Given the user has no videos in this list
      When the page is shown
      Then it says the list is empty, with no cards and no paginator
    */
    await open(`/me/${list}`);
    await answer([]);

    expect(element().textContent).toContain(empty);
    expect(cards()).toEqual([]);
    expect(element().querySelector('app-pagination')).toBeNull();
  });

  it('asks again whenever a video changes anywhere', async () => {
    /*
      Given page 2 is shown
      When another tab reports a video updated, then a directory deleted
      Then page 2 is asked for again each time
    */
    await open(`/me/${list}?page=2`);
    await answer([aSearchedVideo({ id: 'v1' })], { page: 2, totalCount: 25 });
    const events = TestBed.inject(VideoUpdateEventService);

    events.emitUpdated(['x']);
    await settle();
    expect(await answer([aSearchedVideo({ id: 'v1' })], { page: 2, totalCount: 25 })).toEqual({ input: { page: 2 } });

    events.emitDirectoryDeleted('local/movies');
    await settle();
    expect(await answer([aSearchedVideo({ id: 'v1' })], { page: 2, totalCount: 25 })).toEqual({ input: { page: 2 } });
  });

  it('falls back to the last page when the list shrank under the one shown', async () => {
    /*
      Given page 1 was shown, then the page is opened with ?page=3
      When the backend says the list is only 25 long (2 pages)
      Then the URL moves to ?page=2 and page 2 is asked for
      When the user goes back
      Then page 1 is shown, not page 3 again
    */
    await open(`/me/${list}?page=1`);
    await answer([aSearchedVideo({ id: 'v1' })], { totalCount: 45 });
    await harness.navigateByUrl(`/me/${list}?page=3`);
    await settle();
    await answer([], { page: 3, totalCount: 25 });

    expect(router.url).toBe(`/me/${list}?page=2`);
    expect(await answer([aSearchedVideo({ id: 'v21' })], { page: 2, totalCount: 25 })).toEqual({ input: { page: 2 } });

    TestBed.inject(Location).back();
    await settle();
    expect(router.url).toBe(`/me/${list}?page=1`);
    expect(await answer([aSearchedVideo({ id: 'v1' })], { totalCount: 25 })).toEqual({ input: { page: 1 } });
  });
});
