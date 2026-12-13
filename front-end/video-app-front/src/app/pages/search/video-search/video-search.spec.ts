import { Component } from '@angular/core';
import { Location } from '@angular/common';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatAutocompleteHarness } from '@angular/material/autocomplete/testing';
import { MatButtonHarness } from '@angular/material/button/testing';
import { MatMenuHarness } from '@angular/material/menu/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { VideoSearch } from './video-search';
import { RelatedTagsDocument, SearchFrom, SearchVideosDocument, VideoSortOption } from '../../../core/graphql/generated/graphql';
import { HttpClientService } from '../../../services/Http-client-service/Http-client.service';
import { ToastService } from '../../../services/toast-service/toast.service';
import { VideoUpdateEventService } from '../../../services/video-update-event-service/video-update-event.service';
import { SearchedVideo } from '../../../shared/models/GQL-result.model';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { FakeThumbnails, fakeBlobUrls } from '../../../../testing/thumbnail-fixtures';
import { aSearchedVideo } from '../../../../testing/video-fixtures';

const tick = (ms = 0) => new Promise<void>(resolve => setTimeout(resolve, ms));
/** Suggestions are asked for this long after typing pauses. */
const SUGGESTION_DEBOUNCE = 500;

@Component({ template: '' })
class Blank {}

describe('VideoSearch', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;

  async function open(url = '/search/videos') {
    fakeBlobUrls();
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: 'search/videos', component: VideoSearch },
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

  async function settle(ms = 0) {
    await tick(ms);
    harness.detectChanges();
    await harness.fixture.whenStable();
  }

  /** Answers the one search waiting; returns what it asked for. */
  async function answer(videos: SearchedVideo[] = [aSearchedVideo()], { totalCount = videos.length, size = 10 } = {}) {
    const op = apollo.expectOne(SearchVideosDocument);
    op.flushData({
      SearchVideos: {
        __typename: 'VideoSearchResult',
        pagination: { __typename: 'Pagination', size, totalCount, currentPageNumber: 1 },
        videos,
      },
    });
    await settle();
    return op.operation.variables['input'];
  }

  const searchedNothing = () => apollo.expectNone(SearchVideosDocument);

  const page = () => harness.routeNativeElement!;
  const text = () => page().textContent!.replace(/\s+/g, ' ');
  const url = () => decodeURIComponent(TestBed.inject(Router).url);
  const tagInput = () => page().querySelector<HTMLInputElement>('app-tag-chip-input input')!;
  const authorInput = () => page().querySelector<HTMLInputElement>('input[aria-label="Author"]')!;
  const titleInput = () => page().querySelector<HTMLInputElement>('input[aria-label="Title"]')!;
  const sortShown = () => page().querySelector('button[aria-label^="Sort by"]')!.getAttribute('aria-label');
  const searchButton = () => page().querySelector<HTMLButtonElement>('button[aria-label="Search"]')!;
  const chips = () => [...page().querySelectorAll('mat-chip')].map(chip => chip.textContent!.replace('cancel', '').trim());
  const cards = () => [...page().querySelectorAll('app-video-card p.font-semibold')].map(p => p.textContent!.trim());
  const loader = () => TestbedHarnessEnvironment.loader(harness.fixture);

  async function type(field: HTMLInputElement, value: string) {
    field.value = value;
    field.dispatchEvent(new Event('input'));
    await settle();
  }

  async function pressEnter(field: HTMLInputElement) {
    field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    await settle();
  }

  /** Adds a tag the library has: types it, lets its suggestions arrive and presses Enter. */
  async function addTag(tag: string) {
    await type(tagInput(), tag);
    await settle(SUGGESTION_DEBOUNCE + 50);
    await answerTyped(tag, [tag]);
    await pressEnter(tagInput());
  }

  /** Answers the question which existing tags fit the typed text. */
  async function answerTyped(typed: string, tags: string[]) {
    apollo.expectOne(op => op.operationName === 'GetSuggestions' && op.variables['input'].keyword.keyWord === typed)
      .flushData({ getSuggestions: tags });
    await settle();
  }

  async function removeTag(tag: string) {
    page().querySelector<HTMLButtonElement>(`button[aria-label="Remove ${tag}"]`)!.click();
    await settle();
  }

  const sortMenu = () => loader().getHarness(MatMenuHarness.with({ selector: '[aria-label^="Sort by"]' }));

  async function sortBy(label: string) {
    await (await sortMenu()).clickItem({ text: label });
    await settle();
  }

  async function goBack() {
    TestBed.inject(Location).back();
    await settle(10);
  }

  it.each(['/search/videos', '/search/videos?currentPageNumber=2'])('waits for the user to search on %s', async opened => {
    /*
      Scenario: F1
      Given the page is opened with no search in the URL, or with only the page parameter of old links
      Then the search bar sits in the middle of the page, with no results area
      And nothing is searched
    */
    await open(opened);

    expect(page().querySelector('.justify-center.flex-col')).not.toBeNull();
    expect(page().querySelector('.animate-fade-in')).toBeNull();
    searchedNothing();
  });

  it('searches the whole library when nothing is filled in', async () => {
    /*
      Scenario: F1
      Given the page is opened
      When the user clicks search with every field empty
      Then the URL says so with its page, and all videos are searched, last updated first
    */
    await open();

    searchButton().click();
    await settle();

    expect(url()).toBe('/search/videos?sort=LastUpdate&page=1');
    expect(await answer()).toEqual({
      tags: [],
      author: { keyWord: undefined },
      titleKeyword: { keyWord: undefined },
      sortBy: VideoSortOption.LastUpdate,
      currentPageNumber: 1,
      fromPage: SearchFrom.SearchPage,
    });
  });

  it('restores the whole search from the URL', async () => {
    /*
      Scenario: F2
      Given a URL with tags "beach" and "sea", author "bob", title "cat", sorted by most loved, page 2
      When the page is opened on it, as a link or a refresh does
      Then exactly that is searched
      And the tags, the fields and the sort show it
      When 25 videos match, 10 per page, and the page holds "a" and "b"
      Then "a" and "b" are shown with 3 pages to pick from
    */
    await open('/search/videos?tag=beach&tag=sea&author=bob&title=cat&sort=MostLoved&page=2');

    expect(await answer([aSearchedVideo({ name: 'a' }), aSearchedVideo({ name: 'b' })], { totalCount: 25 })).toEqual({
      tags: ['beach', 'sea'],
      author: { keyWord: 'bob' },
      titleKeyword: { keyWord: 'cat' },
      sortBy: VideoSortOption.MostLoved,
      currentPageNumber: 2,
      fromPage: SearchFrom.SearchPage,
    });
    expect(chips()).toEqual(['beach', 'sea']);
    expect([authorInput().value, titleInput().value, sortShown()]).toEqual(['bob', 'cat', 'Sort by: Most Loved']);
    expect(cards()).toEqual(['a', 'b']);
    const pageNumbers = await loader().getAllHarnesses(MatButtonHarness.with({ selector: 'app-pagination [matButton]' }));
    expect(await Promise.all(pageNumbers.map(b => b.getText()))).toEqual(['1', '2', '3']);
  });

  it.each(['sort=Loved&page=0', 'sort=Latest&page=abc', 'sort=&page=-3', 'sort=nonsense&page=1.5'])(
    'falls back to the defaults on "%s"', async params => {
      /*
        Scenario: F2
        Given a URL with title "cat" and a sort and a page that mean nothing
        When the page is opened on it
        Then "cat" is searched, last updated first, from page 1, and the sort shows "Last Updated"
      */
      await open(`/search/videos?title=cat&${params}`);

      expect(await answer()).toMatchObject({
        titleKeyword: { keyWord: 'cat' }, sortBy: VideoSortOption.LastUpdate, currentPageNumber: 1,
      });
      expect(sortShown()).toBe('Sort by: Last Updated');
    });

  it('offers the global sorts', async () => {
    /*
      Given the page is opened
      Then the sorts are "Last Updated", "Most Loved", "Most Viewed" and "Longest", "Last Updated" chosen
    */
    await open();

    expect(sortShown()).toBe('Sort by: Last Updated');
    const menu = await sortMenu();
    await menu.open();
    expect(await Promise.all((await menu.getItems()).map(item => item.getText())))
      .toEqual(['Last Updated', 'Most Loved', 'Most Viewed', 'Longest']);
  });

  it('searches at once when a tag is added or removed', async () => {
    /*
      Scenario: F3
      Given page 3 of the videos tagged "beach" is shown
      When the user adds the tag "sea"
      Then the videos with both tags are searched, from page 1
      When the user removes "beach"
      Then the videos tagged "sea" are searched, from page 1
    */
    await open('/search/videos?tag=beach&page=3');
    await answer([aSearchedVideo()], { totalCount: 30 });

    await addTag('sea');
    expect(url()).toBe('/search/videos?tag=beach&tag=sea&sort=LastUpdate&page=1');
    expect(await answer()).toMatchObject({ tags: ['beach', 'sea'], currentPageNumber: 1 });

    await removeTag('beach');
    expect(url()).toBe('/search/videos?tag=sea&sort=LastUpdate&page=1');
    expect(await answer()).toMatchObject({ tags: ['sea'], currentPageNumber: 1 });
  });

  it('sorts at once, on the page on screen, since a sort never changes how many match', async () => {
    /*
      Scenario: F3
      Given page 2 of a search for "cat" is shown
      When the user sorts by longest
      Then longest is searched, still on page 2
    */
    await open('/search/videos?title=cat&page=2');
    await answer([aSearchedVideo()], { totalCount: 30 });

    await sortBy('Longest');

    expect(url()).toBe('/search/videos?title=cat&sort=Longest&page=2');
    expect(await answer([aSearchedVideo()], { totalCount: 30 })).toMatchObject({ sortBy: VideoSortOption.Longest, currentPageNumber: 2 });
  });

  it.each([
    ['author', authorInput, { author: { keyWord: 'bobby' } }],
    ['title', titleInput, { titleKeyword: { keyWord: 'bobby' } }],
  ] as const)('searches at once when a suggested %s is picked', async (param, field, searched) => {
    /*
      Scenario: F3
      Given the user typed "bob" in the field and "bobby" is suggested
      When the user picks "bobby"
      Then "bobby" is searched in that field, without pressing anything else
    */
    await open();
    await type(field(), 'bob');
    await settle(SUGGESTION_DEBOUNCE + 50);
    apollo.match(op => op.operationName === 'GetSuggestions' && op.variables['input'].keyword.keyWord === 'bob')
      .forEach(op => op.flushData({ getSuggestions: ['bobby'] }));
    await settle();
    searchedNothing();

    const autocomplete = await loader().getHarness(MatAutocompleteHarness.with({ value: 'bob' }));
    await autocomplete.selectOption({ text: 'bobby' });
    await settle();

    expect(url()).toBe(`/search/videos?${param}=bobby&sort=LastUpdate&page=1`);
    expect(await answer()).toMatchObject(searched);
  });

  it('searches typed text only on Enter or the search button', async () => {
    /*
      Scenario: F3
      Given page 2 of the videos tagged "beach" is shown
      When the user types author "bob"
      Then nothing is searched
      When the user presses Enter
      Then "bob" is searched among them, from page 1
      When the user types title " cat " and clicks search
      Then "cat" is searched too
    */
    await open('/search/videos?tag=beach&page=2');
    await answer([aSearchedVideo()], { totalCount: 30 });

    await type(authorInput(), 'bob');
    searchedNothing();

    await pressEnter(authorInput());
    expect(url()).toBe('/search/videos?tag=beach&author=bob&sort=LastUpdate&page=1');
    expect(await answer()).toMatchObject({ tags: ['beach'], author: { keyWord: 'bob' }, currentPageNumber: 1 });

    await type(titleInput(), ' cat ');
    searchButton().click();
    await settle();
    expect(await answer()).toMatchObject({ tags: ['beach'], author: { keyWord: 'bob' }, titleKeyword: { keyWord: 'cat' } });
  });

  it('searches with the text typed so far when a tag is added or the sort changes', async () => {
    /*
      Scenario: F4
      Given the user typed author "bob" without searching
      When the user adds the tag "sea"
      Then the videos tagged "sea" by "bob" are searched
      When page 2 is shown and the user types title "cat" and sorts by longest
      Then "cat" is searched too, from page 1, since it changes how many match
    */
    await open();
    await type(authorInput(), 'bob');

    await addTag('sea');
    expect(await answer([aSearchedVideo()], { totalCount: 30 })).toMatchObject({ tags: ['sea'], author: { keyWord: 'bob' } });
    expect(authorInput().value).toBe('bob');

    await harness.navigateByUrl('/search/videos?tag=sea&author=bob&page=2');
    await settle();
    await answer([aSearchedVideo()], { totalCount: 30 });
    await type(titleInput(), 'cat');
    await sortBy('Longest');
    expect(await answer()).toMatchObject({ titleKeyword: { keyWord: 'cat' }, sortBy: VideoSortOption.Longest, currentPageNumber: 1 });
  });

  it('leaves text that is too long in its field, and searches with the rest', async () => {
    /*
      Scenario: F4
      Given the user typed a 201-character title and author "bob"
      Then the search button is disabled, and Enter searches nothing
      When the user adds the tag "sea"
      Then the videos tagged "sea" by "bob" are searched, without a title
      And the long title is still in its field
    */
    const tooLong = 'x'.repeat(201);
    await open();
    await type(titleInput(), tooLong);
    await type(authorInput(), 'bob');

    expect(searchButton().disabled).toBe(true);
    await pressEnter(titleInput());
    searchedNothing();

    await addTag('sea');
    expect(await answer()).toMatchObject({ tags: ['sea'], author: { keyWord: 'bob' }, titleKeyword: { keyWord: undefined } });
    expect(titleInput().value).toBe(tooLong);
  });

  it('goes back to the previous search', async () => {
    /*
      Scenario: F5
      Given the user searched author "bob", then added the tag "sea"
      When the user goes back
      Then author "bob" alone is searched, and the tag is gone from the bar
      When the user goes back again
      Then the page waits for a search, with an empty author
    */
    await open();
    await type(authorInput(), 'bob');
    await pressEnter(authorInput());
    await answer();
    await addTag('sea');
    await answer();

    await goBack();
    expect(await answer()).toMatchObject({ tags: [], author: { keyWord: 'bob' } });
    expect(chips()).toEqual([]);

    await goBack();
    expect(url()).toBe('/search/videos');
    expect(page().querySelector('.animate-fade-in')).toBeNull();
    expect(authorInput().value).toBe('');
    searchedNothing();
  });

  it('turns the page through the URL', async () => {
    /*
      Given page 1 of 3 of a search is shown
      When the user picks page 2
      Then page 2 is opened and searched for, with the same search
    */
    await open('/search/videos?tag=sea&sort=Longest');
    await answer([aSearchedVideo()], { totalCount: 30 });

    await (await loader().getHarness(MatButtonHarness.with({ text: '2' }))).click();
    await settle();

    expect(url()).toBe('/search/videos?tag=sea&sort=Longest&page=2');
    expect(await answer([aSearchedVideo()], { totalCount: 30 })).toMatchObject({ tags: ['sea'], sortBy: VideoSortOption.Longest, currentPageNumber: 2 });
  });

  it('moves to the last page when the one asked for is past it, and going back does not return there', async () => {
    /*
      Scenario: F5
      Given page 1 of a search was shown, then page 9 of it is opened
      When only 2 pages match
      Then page 2 is opened in its place
      When the user goes back
      Then page 1 is shown, not page 9 again
    */
    await open('/search/videos?tag=sea&page=1');
    await answer([aSearchedVideo()], { totalCount: 20 });
    await harness.navigateByUrl('/search/videos?tag=sea&page=9');
    await settle();

    await answer([], { totalCount: 20 });
    expect(url()).toBe('/search/videos?tag=sea&page=2');
    await answer([aSearchedVideo()], { totalCount: 20 });

    await goBack();
    expect(url()).toBe('/search/videos?tag=sea&page=1');
    await answer([aSearchedVideo()], { totalCount: 20 });
  });

  it('moves to the last page even from one the backend would refuse', async () => {
    /*
      Scenario: F5
      Given the backend accepts pages up to 10000
      When page 99999 of a search with 2 pages is opened
      Then page 10000 is asked for, and page 2 is opened in its place
    */
    await open('/search/videos?tag=sea&page=99999');

    expect(await answer([], { totalCount: 20 })).toMatchObject({ currentPageNumber: 10000 });
    expect(url()).toBe('/search/videos?tag=sea&page=2');
    await answer();
  });

  it('says when nothing matched or the search failed, and tries again on request', async () => {
    /*
      Given a search that matches nothing
      Then it says "No videos found"
      Given instead a search that fails
      Then it says "Failed to load search results"
      When the user clicks search again without changing anything
      Then the same search is sent again
    */
    await open('/search/videos?title=cat&sort=LastUpdate&page=1');
    await answer([]);
    expect(text()).toContain('No videos found');

    await sortBy('Longest');
    apollo.expectOne(SearchVideosDocument).networkError(new Error('down'));
    await settle();
    expect(text()).toContain('Failed to load search results');

    searchButton().click();
    await settle();
    expect(await answer()).toMatchObject({ titleKeyword: { keyWord: 'cat' }, sortBy: VideoSortOption.Longest });
  });

  it('clears a field with its close button, searching only once asked to', async () => {
    /*
      Given a search for title "cat"
      When the user clicks the close button of the title
      Then the title is empty and nothing is searched yet
    */
    await open('/search/videos?title=cat');
    await answer();

    page().querySelector<HTMLButtonElement>('button[aria-label="Clear Title"]')!.click();
    await settle();

    expect(titleInput().value).toBe('');
    searchedNothing();
  });

  it('searches again when any video changes, since what matches may have changed', async () => {
    /*
      Scenario: F10 (videos)
      Given the page waits for a search
      When a video is changed elsewhere
      Then nothing is searched
      Given a search for the tag "sea", holding "a"
      When another video "x" is changed elsewhere
      Then the same search runs again and "x" can join it
    */
    await open();
    const events = TestBed.inject(VideoUpdateEventService);
    events.emitUpdated(['x']);
    await settle();
    searchedNothing();

    await harness.navigateByUrl('/search/videos?tag=sea');
    await settle();
    await answer([aSearchedVideo({ id: 'a' })]);

    events.emitUpdated(['x']);
    await settle();
    expect(await answer([aSearchedVideo({ id: 'a' }), aSearchedVideo({ id: 'x' })])).toMatchObject({ tags: ['sea'] });
    expect(cards()).toEqual(['a', 'x']);
  });

  it('leaves a tag still being typed out of the search', async () => {
    /*
      Given the user typed author "bob" and, in the tag field, "bea", neither followed by Enter
      When the user clicks search
      Then only author "bob" is searched, with no tags
      And no tag is added, and "bea" stays in the tag field
    */
    await open();
    await type(authorInput(), 'bob');
    await type(tagInput(), 'bea');

    searchButton().click();
    await settle();

    expect(await answer()).toMatchObject({ tags: [], author: { keyWord: 'bob' } });
    expect(chips()).toEqual([]);
    expect(tagInput().value).toBe('bea');
  });

  describe('related tags', () => {
    /** Answers the one request for related tags waiting; returns what it asked for. */
    async function answerRelated(...tags: [string, number][]) {
      await settle(SUGGESTION_DEBOUNCE + 50);
      const op = apollo.expectOne(RelatedTagsDocument);
      op.flushData({ relatedTags: tags.map(([name, count]) => ({ __typename: 'VideoTag', name, count })) });
      await settle();
      return op.operation.variables['input'];
    }

    const tagField = () => loader().getHarness(MatAutocompleteHarness.with({ ancestor: 'app-tag-chip-input' }));

    /** What the empty tag field offers once the user clicks it. */
    async function offered() {
      const field = await tagField();
      await (await field.host()).click();
      return Promise.all((await field.getOptions()).map(async option => (await option.getText()).replace(/\s+/g, ' ')));
    }

    it('suggests the tags of the whole library before any search, and searches the one picked', async () => {
      /*
        Scenario: F7
        Given the page waits for a search, and the library holds "beach" 312 times and "sea" 40 times
        When the user clicks the empty tag field
        Then "beach (312)" and "sea (40)" are suggested, in that order
        When the user types author "bob" and picks "sea"
        Then the videos tagged "sea" by "bob" are searched
        And the tags suggested next are those of these videos
      */
      await open();
      expect(await answerRelated(['beach', 312], ['sea', 40])).toEqual({
        tags: [], author: { keyWord: undefined }, titleKeyword: { keyWord: undefined },
      });
      expect(await offered()).toEqual(['beach (312)', 'sea (40)']);

      await type(authorInput(), 'bob');
      await (await tagField()).selectOption({ text: /^sea/ });
      await settle();

      expect(url()).toBe('/search/videos?tag=sea&author=bob&sort=LastUpdate&page=1');
      expect(await answer()).toMatchObject({ tags: ['sea'], author: { keyWord: 'bob' } });
      expect(await answerRelated(['beach', 5])).toMatchObject({ tags: ['sea'], author: { keyWord: 'bob' } });
      expect(await offered()).toEqual(['beach (5)']);
    });

    it('asks again only when what matches may have changed, not for another page or sort', async () => {
      /*
        Scenario: F7
        Given page 1 of the videos tagged "sea" is shown with their related tags
        When the user turns to page 2, then sorts by longest
        Then the related tags are not asked for again
        When the user searches "cat" among them
        Then they are
      */
      await open('/search/videos?tag=sea&page=1');
      await answer([aSearchedVideo()], { totalCount: 30 });
      await answerRelated(['beach', 5]);

      await harness.navigateByUrl('/search/videos?tag=sea&page=2');
      await settle();
      await answer([aSearchedVideo()], { totalCount: 30 });
      await sortBy('Longest');
      await answer([aSearchedVideo()], { totalCount: 30 });
      await settle(SUGGESTION_DEBOUNCE + 50);
      apollo.expectNone(RelatedTagsDocument);

      await type(titleInput(), 'cat');
      await pressEnter(titleInput());
      await answer();
      expect(await answerRelated(['beach', 2])).toMatchObject({ tags: ['sea'], titleKeyword: { keyWord: 'cat' } });
    });

    it('leaves the search alone when they fail to load', async () => {
      /*
        Scenario: F7
        Given the videos titled "cat" are searched
        When their related tags fail to load
        Then the results are shown, no tag is suggested and no toast appears
      */
      await open('/search/videos?title=cat');
      const toast = vi.spyOn(TestBed.inject(ToastService), 'emitNewToast');
      await answer([aSearchedVideo({ id: 'b' })]);
      await settle(SUGGESTION_DEBOUNCE + 50);
      apollo.expectOne(RelatedTagsDocument).networkError(new Error('down'));
      await settle();

      expect(cards()).toEqual(['b']);
      expect(await offered()).toEqual(['No tags to suggest']);
      expect(toast).not.toHaveBeenCalled();
    });
  });
});
