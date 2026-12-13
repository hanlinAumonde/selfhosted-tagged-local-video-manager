import { Component } from '@angular/core';
import { Location } from '@angular/common';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { AuthorPage } from './author';
import { AuthorVideosDocument, VideoSortOption } from '../../core/graphql/generated/graphql';
import { HttpClientService } from '../../services/Http-client-service/Http-client.service';
import { ToastService } from '../../services/toast-service/toast.service';
import { VideoUpdateEventService } from '../../services/video-update-event-service/video-update-event.service';
import { SearchedVideo } from '../../shared/models/GQL-result.model';
import { apolloAsInTheApp } from '../../../testing/apollo-testing';
import { FakeThumbnails, fakeBlobUrls } from '../../../testing/thumbnail-fixtures';
import { aSearchedVideo } from '../../../testing/video-fixtures';

const tick = (ms = 0) => new Promise<void>(resolve => setTimeout(resolve, ms));

@Component({ template: '' })
class Blank {}

describe('AuthorPage', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;

  async function open(url: string) {
    fakeBlobUrls();
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: 'author/:name', component: AuthorPage },
          { path: '**', component: Blank },
        ]),
        { provide: HttpClientService, useValue: new FakeThumbnails() },
      ],
    });
    apollo = apolloAsInTheApp();
    // As the app does on start: without it the router ignores the back button.
    TestBed.inject(Router).setUpLocationChangeListener();
    harness = await RouterTestingHarness.create(url);
    await settle();
  }

  afterEach(() => apollo.verify());

  async function settle(ms = 0) {
    await tick(ms);
    harness.detectChanges();
    await harness.fixture.whenStable();
  }

  /** Answers the one request waiting; returns what it asked for. */
  async function answer(videos: SearchedVideo[], { totalCount = videos.length } = {}) {
    const op = apollo.expectOne(AuthorVideosDocument);
    op.flushData({
      authorVideos: {
        __typename: 'VideoSearchResult',
        pagination: { __typename: 'Pagination', size: 20, totalCount, currentPageNumber: 1 },
        videos,
      },
    });
    await settle();
    return op.operation.variables['input'];
  }

  const page = () => harness.routeNativeElement!;
  const url = () => TestBed.inject(Router).url;
  const heading = () => page().querySelector('h1')!.textContent!.trim();
  const cards = () => [...page().querySelectorAll('app-video-card p.font-semibold')].map(p => p.textContent!.trim());
  const sorts = () => [...page().querySelectorAll<HTMLAnchorElement>('nav[aria-label="Sort by"] a')];
  const sortLabels = () => sorts().map(link => link.querySelector('span')!.textContent!.trim());
  const currentSorts = () => sorts().filter(link => link.getAttribute('aria-current') === 'true')
    .map(link => link.querySelector('span')!.textContent!.trim());
  const pageButton = (n: number) =>
    [...page().querySelectorAll<HTMLButtonElement>('app-pagination button')].find(b => b.textContent!.trim() === String(n))!;

  it('shows the author and their videos, last updated first', async () => {
    /*
      Scenario: F11
      Given the page of author "Ann Lee" is opened
      Then the videos of exactly "Ann Lee" are asked for, last updated first
      When they are "a" and "b"
      Then "Ann Lee" heads the page, above "a" and "b"
      And the navigation beside them holds "Last Updated", "Most Loved" and "Most Viewed", the first one current
    */
    await open('/author/Ann%20Lee');

    expect(await answer([aSearchedVideo({ name: 'a' }), aSearchedVideo({ name: 'b' })])).toEqual({
      name: 'Ann Lee', sortBy: VideoSortOption.LastUpdate, currentPageNumber: 1,
    });
    expect(heading()).toBe('Ann Lee');
    expect(cards()).toEqual(['a', 'b']);
    expect(sortLabels()).toEqual(['Last Updated', 'Most Loved', 'Most Viewed']);
    expect(currentSorts()).toEqual(['Last Updated']);
  });

  it('opens another sort from its first page, and goes back to the page left', async () => {
    /*
      Scenario: F11
      Given page 3 of the 45 videos of "ann", last updated first
      When the user opens "Most Loved"
      Then page 1 of the most loved is asked for, and "Most Loved" is the current one
      When the user goes back
      Then page 3 is asked for again, last updated first
    */
    await open('/author/ann?page=3');
    await answer([aSearchedVideo()], { totalCount: 45 });

    sorts()[1].click();
    await settle();

    expect(url()).toBe('/author/ann?sort=MostLoved');
    expect(await answer([aSearchedVideo()], { totalCount: 45 }))
      .toEqual({ name: 'ann', sortBy: VideoSortOption.MostLoved, currentPageNumber: 1 });
    expect(currentSorts()).toEqual(['Most Loved']);

    TestBed.inject(Location).back();
    await settle(10);
    expect(url()).toBe('/author/ann?page=3');
    expect(await answer([aSearchedVideo()], { totalCount: 45 }))
      .toEqual({ name: 'ann', sortBy: VideoSortOption.LastUpdate, currentPageNumber: 3 });
    expect(currentSorts()).toEqual(['Last Updated']);
  });

  it('keeps the sort and the page in the URL', async () => {
    /*
      Scenario: F11
      Given page 1 of the 45 videos of "ann", most loved first
      When the user picks page 2
      Then the URL says both, and page 2 of the most loved is asked for
      When the page is opened on that URL afresh
      Then the same is asked for, and the navigation shows the sort
    */
    await open('/author/ann?sort=MostLoved');
    await answer([aSearchedVideo()], { totalCount: 45 });

    pageButton(2).click();
    await settle();

    const asked = { name: 'ann', sortBy: VideoSortOption.MostLoved, currentPageNumber: 2 };
    expect(url()).toBe('/author/ann?sort=MostLoved&page=2');
    expect(await answer([aSearchedVideo()], { totalCount: 45 })).toEqual(asked);

    TestBed.resetTestingModule();
    await open('/author/ann?sort=MostLoved&page=2');
    expect(await answer([aSearchedVideo()], { totalCount: 45 })).toEqual(asked);
    expect(currentSorts()).toEqual(['Most Loved']);
  });

  it.each(['sort=Longest&page=0', 'sort=nonsense&page=x'])('falls back to the defaults on "%s"', async params => {
    /*
      Given a URL with a sort this page does not offer and a page that means nothing
      When it is opened
      Then the first page is asked for, last updated first, as the navigation shows
    */
    await open(`/author/ann?${params}`);

    expect(await answer([aSearchedVideo()])).toEqual({ name: 'ann', sortBy: VideoSortOption.LastUpdate, currentPageNumber: 1 });
    expect(currentSorts()).toEqual(['Last Updated']);
  });

  it('follows the URL to another author', async () => {
    /*
      Scenario: F11
      Given page 3 of the videos of "ann" is shown
      When the page of "bob" is opened from there
      Then only the first page of "bob" is asked for, and the page shows "bob" and their video "c"
    */
    await open('/author/ann?page=3');
    await answer([aSearchedVideo({ name: 'a' })], { totalCount: 45 });

    await harness.navigateByUrl('/author/bob');
    await settle();

    expect(await answer([aSearchedVideo({ name: 'c' })])).toEqual({ name: 'bob', sortBy: VideoSortOption.LastUpdate, currentPageNumber: 1 });
    expect(heading()).toBe('bob');
    expect(cards()).toEqual(['c']);
  });

  it.each(['nobody', 'Unknown'])('says so when there are no videos by "%s"', async name => {
    /*
      Scenario: F12
      Given the backend has no videos by that name
      When their page is opened
      Then the name heads the page, above "No videos by this author", with nothing to sort
      And the page stays where it is, without a toast
    */
    await open(`/author/${name}`);
    const toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast');

    await answer([]);

    expect(heading()).toBe(name);
    expect(page().textContent).toContain('No videos by this author');
    expect(sorts()).toEqual([]);
    expect(cards()).toEqual([]);
    expect(url()).toBe(`/author/${name}`);
    expect(toast).not.toHaveBeenCalled();
  });

  it('does not claim there are no videos when they failed to load', async () => {
    /*
      Given the request for the videos of "ann" fails
      Then the page does not say "No videos by this author"
    */
    await open('/author/ann');

    apollo.expectOne(AuthorVideosDocument).networkError(new Error('down'));
    await settle();

    expect(heading()).toBe('ann');
    expect(page().textContent).not.toContain('No videos by this author');
    expect(page().textContent).toContain('Failed to load videos');
  });

  it('asks again when any video changes, and leaves a page that is gone', async () => {
    /*
      Scenario: F13
      Given page 1 of the videos of "ann" was shown, then page 2
      When a video is changed elsewhere and only one page remains
      Then page 1 is opened in its place
      When the user goes back
      Then page 1 is shown, not page 2 again
    */
    await open('/author/ann?page=1');
    await answer([aSearchedVideo()], { totalCount: 21 });
    pageButton(2).click();
    await settle();
    await answer([aSearchedVideo()], { totalCount: 21 });

    TestBed.inject(VideoUpdateEventService).emitUpdated(['x']);
    await settle();
    await answer([], { totalCount: 20 });
    expect(url()).toBe('/author/ann?page=1');
    await answer([aSearchedVideo()], { totalCount: 20 });

    TestBed.inject(Location).back();
    await settle(10);
    expect(url()).toBe('/author/ann?page=1');
  });
});
