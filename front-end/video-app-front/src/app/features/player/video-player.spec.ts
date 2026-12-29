import { DeferBlockBehavior, DeferBlockState, TestBed } from '@angular/core/testing';
import { Title } from '@angular/platform-browser';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { MatDialog } from '@angular/material/dialog';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';
import { Subject } from 'rxjs';
import { MockInstance } from 'vitest';

import { VideoPlayer } from './video-player';
import {
  GetVideoByIdDocument,
  MeDocument,
  RecordVideoViewDocument,
  SetVideoLovedDocument,
  AuthUser,
} from '@core/graphql/generated/graphql';
import { ThumbnailService } from '@shared/video/thumbnail.service';
import { ToastService } from '@core/toast/toast.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { ResultState } from '@core/graphql/result-state';
import { VideoDetail } from '@core/api/catalog/catalog-api.model';
import { ToastType } from '@core/toast/toast.model';
import { VideoEditPanel } from '@shared/video/video-edit-panel/video-edit-panel';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { FakeThumbnails, fakeBlobUrls } from '@testing/thumbnail-fixtures';
import { aVideoDetail } from '@testing/video-fixtures';
import { anAdmin, aUser, logInAs } from '@testing/auth-testing';

const tick = () => new Promise<void>(resolve => setTimeout(resolve));
const loaded = (video: VideoDetail): ResultState<VideoDetail | null> => ({ loading: false, error: null, data: video });
const withTags = (...names: string[]) => names.map(name => ({ __typename: 'VideoTag' as const, name }));

describe('VideoPlayer', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;
  let toast: MockInstance<ToastService['emitNewToast']>;
  let dialog: { open: ReturnType<typeof vi.fn> };
  let closed: Subject<unknown>;
  let resolved: ResultState<VideoDetail | null>;

  async function openPage(state: ResultState<VideoDetail | null>, user: AuthUser = anAdmin()) {
    resolved = state;
    fakeBlobUrls();
    closed = new Subject();
    dialog = { open: vi.fn(() => ({ afterClosed: () => closed })) };
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: 'video/:id', component: VideoPlayer, resolve: { video: () => resolved } },
          { path: '**', children: [] },
        ]),
        { provide: ThumbnailService, useValue: new FakeThumbnails() },
        { provide: MatDialog, useValue: dialog },
      ],
      deferBlockBehavior: DeferBlockBehavior.Manual,
    });
    apollo = apolloAsInTheApp();
    toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast').mockImplementation(() => {});
    await logInAs(user);
    harness = await RouterTestingHarness.create();
    await harness.navigateByUrl(`/video/${state.data?.id ?? 'v1'}`);
    await settle();
  }

  const openVideo = (overrides: Partial<VideoDetail> = {}, user?: AuthUser) =>
    openPage(loaded(aVideoDetail({ id: 'v1', ...overrides })), user);

  afterEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  async function settle() {
    await tick();
    await harness.fixture.whenStable();
  }

  async function showPlayer() {
    const [player] = await harness.fixture.getDeferBlocks();
    await player.render(DeferBlockState.Complete);
    await settle();
  }

  async function play() {
    page().querySelector('video')!.dispatchEvent(new Event('play'));
    await settle();
  }

  const page = () => harness.routeNativeElement!;
  const text = () => page().textContent!.replace(/\s+/g, ' ');
  const heart = () => page().querySelector<HTMLButtonElement>('#love-icon')!;
  const editButton = () => page().querySelector<HTMLButtonElement>('button:has(mat-icon[fonticon="build"])')!;
  const deleteButton = () => page().querySelector<HTMLButtonElement>('button:has(mat-icon[fonticon="delete"])')!;
  const lovedCount = () => page().querySelector('#loved-count')!.textContent!.trim();
  const linkTo = (label: string) =>
    [...page().querySelectorAll<HTMLAnchorElement>('a')].find(a => a.textContent!.trim() === label)!;

  /** Answers the pending setVideoLoved; returns the variables it was sent with. */
  async function answerLoved(loved: boolean, count: number) {
    const op = apollo.expectOne(SetVideoLovedDocument);
    op.flushData({ setVideoLoved: { __typename: 'VideoLovedResult', id: 'v1', loved, lovedCount: count } });
    await settle();
    return op.operation.variables;
  }

  it('shows the video it was opened on', async () => {
    /*
      Given video "v1" named "Trip", by "bob", introduced as "Holiday", tagged "beach", viewed 1520 times,
        3rd in series "Saga"
      When its page is opened
      Then the page shows "Trip", "bob" as its author, "Holiday", "beach", "1.5K" and "Saga #3"
      And the tab title is "Trip - Tagged Local Video App"
      And the player streams "/video/stream/v1"
      And the series playlist lists "Saga"
    */
    await openVideo({
      name: 'Trip', author: 'bob', introduction: 'Holiday', tags: withTags('beach'), viewCount: 1520,
      seriesName: 'Saga', seriesOrder: 3,
    });
    await showPlayer();

    for (const part of ['Trip', 'bob', 'Holiday', 'beach', '1.5K', 'Saga #3', 'Author:']) expect(text()).toContain(part);
    expect(TestBed.inject(Title).getTitle()).toBe('Trip - Tagged Local Video App');
    expect(page().querySelector('video')!.getAttribute('src')).toMatch(/\/video\/stream\/v1$/);
    expect(page().querySelector('app-series-playlist h2')!.textContent!.trim()).toBe('Saga');
    // The first render of the player pulls in the whole Video.js chunk, slow under coverage.
  }, 20_000);

  it('says when the video failed to load', async () => {
    /*
      Given loading the video failed
      When its page is opened
      Then it says "Failed to load video"
    */
    await openPage({ loading: false, error: 'boom', data: null });

    expect(text()).toContain('Failed to load video');
  });

  it('counts a view once, the first time the video plays', async () => {
    /*
      Given the page of video "v1" viewed 4 times
      When the video starts playing
      Then a view of "v1" is recorded
      When the backend answers with 5 views
      Then the page shows 5 views
      When the video plays again
      Then no further view is recorded
    */
    await openVideo({ viewCount: 4 });
    await showPlayer();

    await play();
    const op = apollo.expectOne(RecordVideoViewDocument);
    expect(op.operation.variables).toEqual({ videoId: 'v1' });
    op.flushData({
      recordVideoView: { __typename: 'VideoMutationResult', success: true, video: { __typename: 'Video', id: 'v1', viewCount: 5 } },
    });
    await settle();
    expect(text()).toContain('Views: 5');

    await play();
    apollo.expectNone(RecordVideoViewDocument);
  });

  it('says when the view could not be recorded', async () => {
    /*
      Given the page of video "v1"
      When the video starts playing and recording the view fails
      Then an error toast says the view was not recorded
    */
    await openVideo();
    await showPlayer();

    await play();
    apollo.expectOne(RecordVideoViewDocument).flushData({
      recordVideoView: { __typename: 'VideoMutationResult', success: false, video: null },
    });
    await settle();

    expect(toast).toHaveBeenCalledWith('Failed to record video view', ToastType.Error);
  });

  it('loves the video for this user, shows the new count and tells the other pages', async () => {
    /*
      Given the page of video "v1", not loved by this user, loved by 2 users
      Then the heart is empty with "2" next to it
      When the user clicks the heart
      Then "v1" is marked loved for this user
      When the backend answers loved, now by 3 users
      Then the heart is filled with "3" next to it and the update of "v1" is announced
    */
    await openVideo({ loved: false, lovedCount: 2 });
    const announced = vi.spyOn(TestBed.inject(VideoUpdateEventService), 'emitUpdated').mockImplementation(() => {});
    expect([heart().textContent!.trim(), lovedCount()]).toEqual(['favorite_border', '2']);

    heart().click();
    await settle();
    expect(await answerLoved(true, 3)).toEqual({ videoId: 'v1', loved: true });

    expect([heart().textContent!.trim(), lovedCount()]).toEqual(['favorite', '3']);
    expect(announced).toHaveBeenCalledWith(['v1']);
  });

  it('unloves a video this user loved', async () => {
    /*
      Given the page of video "v1", loved by this user only
      When the user clicks the heart and the backend answers not loved, by 0 users
      Then "v1" was marked not loved, and the heart is empty with "0" next to it
    */
    await openVideo({ loved: true, lovedCount: 1 });

    heart().click();
    await settle();
    expect(await answerLoved(false, 0)).toEqual({ videoId: 'v1', loved: false });

    expect([heart().textContent!.trim(), lovedCount()]).toEqual(['favorite_border', '0']);
  });

  it('says when loving the video failed', async () => {
    /*
      Given the page of video "v1", not loved, loved by 2 users
      When the user clicks the heart and the request fails
      Then an error toast says so, and the heart stays empty with "2" next to it
    */
    await openVideo({ loved: false, lovedCount: 2 });

    heart().click();
    await settle();
    apollo.expectOne(SetVideoLovedDocument).networkError(new Error('down'));
    await settle();

    expect(toast).toHaveBeenCalledWith('Failed to update loved status', ToastType.Error);
    expect([heart().textContent!.trim(), lovedCount()]).toEqual(['favorite_border', '2']);
  });

  it('shows the edits made in the edit panel', async () => {
    /*
      Given the page of video "v1" named "Trip", loved by this user
      When the user opens the edit panel
      Then the panel opens in full mode on "v1"
      When the panel closes having renamed it "Trip 2" and moved it to series "Epic" #1
      Then the page shows "Trip 2" and "Epic #1"
      And the heart of the loved video stays filled: the panel does not edit loved marks
      When the user opens the panel again and dismisses it
      Then the page still shows "Trip 2"
    */
    await openVideo({ name: 'Trip', loved: true });

    editButton().click();
    const [component, config] = dialog.open.mock.lastCall!;
    expect(component).toBe(VideoEditPanel);
    expect(config).toMatchObject({ data: { video: { id: 'v1' } } });

    closed.next({
      success: true,
      video: { id: 'v1', name: 'Trip 2', author: '', introduction: '', seriesName: 'Epic', seriesOrder: 1, tags: [] },
    });
    closed.complete();
    await settle();
    expect(page().querySelector('h1')!.textContent).toBe('Trip 2');
    expect(text()).toContain('Epic #1');
    expect(heart().textContent!.trim()).toBe('favorite');

    closed = new Subject();
    editButton().click();
    closed.next(undefined);
    await settle();
    expect(page().querySelector('h1')!.textContent).toBe('Trip 2');
  });

  it('links the author to their page and a tag to its videos, in a new tab', async () => {
    /*
      Scenario: F14, F15
      Given the page of video "v1" by "Ann Lee", tagged "beach"
      Then "Ann Lee" links to their author page and "beach" to the search for it, each in a new tab
    */
    await openVideo({ author: 'Ann Lee', tags: withTags('beach') });

    expect(['Ann Lee', 'beach'].map(label => [linkTo(label).getAttribute('href'), linkTo(label).target])).toEqual([
      ['/author/Ann%20Lee', '_blank'],
      ['/search/videos?tag=beach', '_blank'],
    ]);
  });

  it.each(['Unknown', ''])('does not link the author when it is "%s"', async author => {
    /*
      Scenario: F14
      Given the page of a video nobody named the author of
      Then the page reads "Unknown", which is not a link
    */
    await openVideo({ author });

    expect(text()).toContain('Unknown');
    expect([...page().querySelectorAll('a')].filter(a => a.textContent!.includes('Unknown'))).toEqual([]);
  });

  it('reloads the video when it is changed elsewhere', async () => {
    /*
      Given the page of video "v1" named "Trip"
      When another video "x" is updated
      Then "v1" is not asked for again
      When "v1" is updated elsewhere
      Then "v1" is asked for again
      When it arrives renamed "Trip 2"
      Then the page shows "Trip 2"
    */
    await openVideo({ name: 'Trip' });
    const events = TestBed.inject(VideoUpdateEventService);

    events.emitUpdated(['x']);
    await settle();
    apollo.expectNone(GetVideoByIdDocument);

    events.emitUpdated(['v1']);
    await settle();
    const op = apollo.expectOne(GetVideoByIdDocument);
    expect(op.operation.variables).toEqual({ videoId: 'v1' });
    op.flushData({ getVideoById: aVideoDetail({ id: 'v1', name: 'Trip 2' }) });
    await settle();

    expect(page().querySelector('h1')!.textContent).toBe('Trip 2');
  });

  it('reloads the video when its series is changed through other videos', async () => {
    /*
      Given the page of video "v1", 3rd in series "Saga"
      When "x" and "y" are updated and series "Epic" changed
      Then "v1" is not asked for again
      When "x" and "y" are updated and series "Saga" changed
      Then "v1" is asked for again
      When it arrives 1st in "Saga"
      Then the page shows "Saga #1"
    */
    await openVideo({ seriesName: 'Saga', seriesOrder: 3 });
    const events = TestBed.inject(VideoUpdateEventService);

    events.emitUpdated(['x', 'y'], ['Epic']);
    await settle();
    apollo.expectNone(GetVideoByIdDocument);

    events.emitUpdated(['x', 'y'], ['Saga']);
    await settle();
    const op = apollo.expectOne(GetVideoByIdDocument);
    expect(op.operation.variables).toEqual({ videoId: 'v1' });
    op.flushData({ getVideoById: aVideoDetail({ id: 'v1', seriesName: 'Saga', seriesOrder: 1 }) });
    await settle();

    expect(text()).toContain('Saga #1');
  });

  it('leaves for the home page when the video is deleted', async () => {
    /*
      Given the page of video "v1"
      When "v1" is deleted
      Then a warning toast says the video was deleted
      And the user lands on the home page
    */
    await openVideo();

    TestBed.inject(VideoUpdateEventService).emitVideosDeleted(['v1']);
    await settle();

    expect(toast).toHaveBeenCalledWith('The video you are watching has been deleted.', ToastType.Warning);
    expect(TestBed.inject(Router).url).toBe('/');
  });

  it('lets an ordinary user love the video, but not edit it', async () => {
    /*
      Given "bob" (user) is logged in on the page of video "v1", not loved
      Then the heart can be clicked
      And there is no edit button
      When "bob" clicks the heart
      Then "v1" is marked loved for "bob"
    */
    await openVideo({ loved: false }, aUser());

    expect(heart().disabled).toBe(false);
    expect(page().querySelector('mat-icon[fonticon="build"]')).toBeNull();

    heart().click();
    await settle();
    expect(await answerLoved(true, 1)).toEqual({ videoId: 'v1', loved: true });
  });

  it('does not offer editing / deleting a video that is being migrated', async () => {
    /*
      Given an admin on the page of video "v1", which is being migrated
      Then the edit button is disabled
      And the delete button is disabled
      And it says the video is being migrated
    */
    await openVideo({ isLocked: true });

    expect(editButton().disabled).toBe(true);
    expect(deleteButton().disabled).toBe(true);
    expect(editButton().getAttribute('aria-label')).toContain('being migrated');
    expect(deleteButton().getAttribute('aria-label')).toContain('being migrated');
  });

  it('offers editing / deleting again once a migration ends in this tab', async () => {
    /*
      Given an admin on the page of video "v1", which is being migrated
      When a migration tracked by this tab ends
      Then "v1" is asked for again
      When it arrives no longer locked
      Then the edit / delete button can be clicked
    */
    await openVideo({ isLocked: true });

    TestBed.inject(VideoUpdateEventService).emitMigrated('Test-category/a', 'Target-category/b');
    await settle();
    const op = apollo.expectOne(GetVideoByIdDocument);
    expect(op.operation.variables).toEqual({ videoId: 'v1' });
    op.flushData({ getVideoById: aVideoDetail({ id: 'v1', isLocked: false }) });
    await settle();

    expect(editButton().disabled).toBe(false);
    expect(deleteButton().disabled).toBe(false);
  });

  it('does not ask for an unlocked video again when a migration ends', async () => {
    /*
      Given an admin on the page of video "v1", which is not being migrated
      When a migration tracked by this tab ends
      Then "v1" is not asked for again
    */
    await openVideo({ isLocked: false });

    TestBed.inject(VideoUpdateEventService).emitMigrated('Test-category/a', 'Target-category/b');
    await settle();

    apollo.expectNone(GetVideoByIdDocument);
  });

  it('checks the session when the video fails to load, and leaves for the login page if it is gone', async () => {
    /*
      Given "alice" is on the page of video "v1"
      When the stream fails to load
      Then the session is checked
      When the backend says nobody is logged in
      Then the app is on "/login?returnUrl=/video/v1"
    */
    await openVideo();
    await showPlayer();

    page().querySelector('video')!.dispatchEvent(new Event('error'));
    await settle();
    apollo.expectOne(MeDocument).flush({ data: { me: null } });
    await settle();
    await settle();

    const url = TestBed.inject(Router).parseUrl(TestBed.inject(Router).url);
    expect(url.root.children['primary'].segments.map(s => s.path)).toEqual(['login']);
    expect(url.queryParams['returnUrl']).toBe('/video/v1');
  });
});
