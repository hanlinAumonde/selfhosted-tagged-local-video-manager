import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import { MatTooltip } from '@angular/material/tooltip';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { Homepage } from './homepage';
import { GetSuggestionsDocument, GetTopTagsDocument, RandomVideosDocument, SearchVideosDocument, VideoSortOption } from '../../core/graphql/generated/graphql';
import { HttpClientService } from '../../services/Http-client-service/Http-client.service';
import { VideoUpdateEventService } from '../../services/video-update-event-service/video-update-event.service';
import { SearchedVideo } from '../../shared/models/GQL-result.model';
import { apolloAsInTheApp } from '../../../testing/apollo-testing';
import { FakeThumbnails, fakeBlobUrls } from '../../../testing/thumbnail-fixtures';
import { aSearchedVideo } from '../../../testing/video-fixtures';
import { anAdmin, aUser, logInAs } from '../../../testing/auth-testing';

const tick = () => new Promise<void>(resolve => setTimeout(resolve));
/** Tag suggestions are asked for this long after typing pauses. */
const TAG_SUGGESTION_DEBOUNCE = 500;
const RANDOM = 'Random Picks';
// The sorted global rails: what a user loved or watched lately is on their own pages.
const RAILS = ['Last Updated', 'Most Viewed'];
const SORT_OF_RAIL = [VideoSortOption.LastUpdate, VideoSortOption.MostViewed];
/** A full batch: the backend's homepage rail size. */
const BATCH = 10;

describe('Homepage', () => {
  let fixture: ComponentFixture<Homepage>;
  let apollo: ApolloTestingController;

  beforeEach(async () => {
    fakeBlobUrls();
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([{ path: 'search', children: [] }]),
        { provide: HttpClientService, useValue: new FakeThumbnails() },
      ],
    });
    apollo = apolloAsInTheApp();
    await logInAs(aUser('bob'));
    await openHomepage();
  });

  /** Opens the home page afresh, as a reload or a later visit does. */
  async function openHomepage() {
    fixture?.destroy();
    fixture = TestBed.createComponent(Homepage);
    await settle();
  }

  afterEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  async function settle() {
    await tick();
    await fixture.whenStable();
  }

  /** Answers every rail still waiting, each with the videos given for its sort. */
  async function answerRails(videosBySort: Partial<Record<VideoSortOption, SearchedVideo[]>> = {}) {
    const pending = apollo.match(SearchVideosDocument);
    for (const op of pending) {
      const videos = videosBySort[op.operation.variables['input'].sortBy as VideoSortOption] ?? [];
      op.flushData({
        SearchVideos: {
          __typename: 'VideoSearchResult',
          pagination: { __typename: 'Pagination', size: 10, totalCount: videos.length, currentPageNumber: 1 },
          videos,
        },
      });
    }
    await settle();
    return pending.map(op => op.operation.variables['input'].sortBy);
  }

  /** Answers the waiting random draw with the videos given; returns the pick tags it carried. */
  async function answerRandom(videos: SearchedVideo[] = []): Promise<string[]> {
    const draw = apollo.expectOne(RandomVideosDocument);
    draw.flushData({ randomVideos: videos });
    await settle();
    return draw.operation.variables['input'].tags;
  }

  const pendingDraws = () => apollo.match(RandomVideosDocument).length;
  const batchOf = (count: number) => Array.from({ length: count }, (_, i) => aSearchedVideo({ id: `r${i}` }));

  async function answerTags(...tags: [string, number][]) {
    apollo.expectOne(GetTopTagsDocument).flushData({
      getTopTags: tags.map(([name, count]) => ({ __typename: 'VideoTag', name, count })),
    });
    await settle();
  }

  const element = () => fixture.nativeElement as HTMLElement;
  const rail = (title: string) =>
    [...element().querySelectorAll('section')].find(section => section.querySelector('h2')!.textContent!.trim() === title)!;
  const cardsIn = (title: string) =>
    [...rail(title).querySelectorAll('app-video-card')].map(card => card.querySelector('p.font-semibold')?.textContent!.trim() ?? '(placeholder)');
  const tagLinks = () => [...rail('Top Tags').querySelectorAll<HTMLAnchorElement>('a')];
  const buttonsIn = (title: string) => [...rail(title).querySelectorAll<HTMLButtonElement>('button')];
  const moreLinks = (title: string) => [...rail(title).querySelectorAll('a')].filter(a => a.textContent!.trim() === 'More');
  const shuffle = () => buttonsIn(RANDOM).find(b => b.textContent!.trim() === 'Shuffle')!;
  const shuffleTooltip = () => fixture.debugElement.queryAll(By.directive(MatTooltip))
    .find(debug => (debug.nativeElement as HTMLElement).contains(shuffle()))!
    .injector.get(MatTooltip);
  const tagsButton = () => buttonsIn(RANDOM).find(b => b.textContent!.trim().startsWith('Tags'))!;
  const pickTagInput = () => rail(RANDOM).querySelector<HTMLInputElement>('app-tag-chip-input input');

  /**
   * Types a pick tag, lets the library's tags matching it (`matches`) arrive, which is when
   * Enter is taken, and presses Enter.
   */
  async function addPickTag(typed: string, matches = [typed]) {
    const input = pickTagInput()!;
    input.value = typed;
    input.dispatchEvent(new Event('input'));
    await new Promise(resolve => setTimeout(resolve, TAG_SUGGESTION_DEBOUNCE + 50));
    apollo.expectOne(op => op.query === GetSuggestionsDocument && op.variables['input'].keyword.keyWord === typed)
      .flushData({ getSuggestions: matches });
    await settle();
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    await settle();
  }

  const emptyNote = (title: string) => rail(title).querySelector('p.italic')?.textContent!.replace(/\s+/g, ' ').trim();

  it('shows the random picks first, then the two rails and the top tags', async () => {
    /*
      Scenario: F1
      Given the home page is opened
      Then the sections read "Random Picks", "Last Updated", "Most Viewed", "Top Tags"
      And the random rail shows 10 placeholder cards while loading, as do the sorted rails
      When the draw returns "a" and "b", "LastUpdate" returns "c" and "MostViewed" returns "d"
      And the top tags are "cats" (3) and "dogs" (1)
      Then one draw was asked for, with no pick tags, along with the "LastUpdate" and "MostViewed" rails
      And the rails show "a", "b" / "c" / "d"
      And "Random Picks" has a "Tags" and a "Shuffle" button and no "More"; the other two have a "More" each
      And the "Shuffle" button shows a refresh icon
      And a hint "Add tags to steer the picks" sits before the "Tags" button
      And the tags read "cats (3)" and "dogs (1)"
    */
    expect([...element().querySelectorAll('section h2')].map(h => h.textContent!.trim())).toEqual([RANDOM, ...RAILS, 'Top Tags']);
    expect(cardsIn(RANDOM)).toEqual(Array(BATCH).fill('(placeholder)'));
    for (const title of RAILS) expect(cardsIn(title).every(card => card === '(placeholder)')).toBe(true);

    const drawnWith = await answerRandom([aSearchedVideo({ id: 'a' }), aSearchedVideo({ id: 'b' })]);
    const asked = await answerRails({
      [VideoSortOption.LastUpdate]: [aSearchedVideo({ id: 'c' })],
      [VideoSortOption.MostViewed]: [aSearchedVideo({ id: 'd' })],
    });
    await answerTags(['cats', 3], ['dogs', 1]);

    expect(drawnWith).toEqual([]);
    expect(asked.sort()).toEqual([...SORT_OF_RAIL].sort());
    expect([RANDOM, ...RAILS].map(cardsIn)).toEqual([['a', 'b'], ['c'], ['d']]);
    expect(buttonsIn(RANDOM).map(b => b.textContent!.trim())).toEqual(['Tags', 'Shuffle']);
    for (const title of RAILS) expect(moreLinks(title)).toHaveLength(1);
    expect(shuffle().querySelector('mat-icon')?.getAttribute('fonticon')).toBe('refresh');
    const hint = tagsButton().previousElementSibling;
    expect(hint?.textContent!.trim()).toBe('Add tags to steer the picks');
    expect(tagLinks().map(a => a.textContent!.replace(/\s+/g, ' ').trim())).toEqual(['cats (3)', 'dogs (1)']);
  });

  it('says when a rail has nothing to show', async () => {
    /*
      Scenario: F6 (no pick tags)
      Given the random draw, with no pick tags, and every sorted rail return no videos
      Then each rail, "Random Picks" included, says no videos are available
      And there is no "More" button
    */
    await answerRandom();
    await answerRails();

    expect([RANDOM, ...RAILS].map(emptyNote)).toEqual(Array(3).fill('No videos available. Check back later!'));
    expect(RAILS.flatMap(moreLinks)).toEqual([]);
  });

  it('draws a new batch on Shuffle, showing placeholders rather than the last batch meanwhile', async () => {
    /*
      Scenario: F2
      Given the random rail shows a full batch "r0".."r9"
      When the user clicks "Shuffle"
      Then the rail shows placeholders, not "r0".."r9", and "Shuffle" is disabled until the draw returns
      And the new draw carries the current pick tags (none)
      When it returns "n"
      Then the rail shows "n"
    */
    await answerRandom(batchOf(BATCH));
    expect(shuffle().disabled).toBe(false);

    shuffle().click();
    await settle();

    expect(cardsIn(RANDOM)).toEqual(Array(BATCH).fill('(placeholder)'));
    expect(shuffle().disabled).toBe(true);
    expect(await answerRandom([aSearchedVideo({ id: 'n' })])).toEqual([]);
    expect(cardsIn(RANDOM)).toEqual(['n']);
  });

  it('disables Shuffle once a draw comes back short, saying every match is shown', async () => {
    /*
      Scenario: F3
      Given a draw returns a full batch of 10
      Then "Shuffle" is enabled, with no tooltip
      When the next draw returns only 9
      Then "Shuffle" is disabled, with the tooltip "All matching videos are shown"
    */
    await answerRandom(batchOf(BATCH));
    expect([shuffle().disabled, shuffleTooltip().disabled]).toEqual([false, true]);

    shuffle().click();
    await settle();
    await answerRandom(batchOf(BATCH - 1));

    expect(shuffle().disabled).toBe(true);
    expect([shuffleTooltip().disabled, shuffleTooltip().message]).toEqual([false, 'All matching videos are shown']);
  });

  it('redraws with a pick tag as soon as it is added, and keeps drawing with it', async () => {
    /*
      Scenario: F4
      Given the random rail shows a full batch, and its tag filter is closed
      When the user clicks "Tags"
      Then the tag filter opens
      When the user adds the pick tag "cats"
      Then a new draw is asked for at once, carrying ["cats"]
      And the button reads "Tags (1)"
      When the user clicks "Shuffle"
      Then the next draw carries ["cats"] too
    */
    await answerRandom(batchOf(BATCH));
    expect(pickTagInput()).toBeNull();

    tagsButton().click();
    await settle();
    expect(pickTagInput()).not.toBeNull();

    await addPickTag('cats');
    expect(await answerRandom(batchOf(BATCH))).toEqual(['cats']);
    expect(tagsButton().textContent!.trim()).toBe('Tags (1)');

    shuffle().click();
    await settle();
    expect(await answerRandom(batchOf(BATCH))).toEqual(['cats']);
  });

  it('takes the typed tag as it is, even when other tags are suggested for it', async () => {
    /*
      Given the tag filter of the random rail is open
      When the user types "ca", the tags matching it, "cats" and "cartoon", arrive and the user presses Enter
      Then "ca" is added, and a new draw is asked for carrying ["ca"]
    */
    await answerRandom(batchOf(BATCH));
    tagsButton().click();
    await settle();

    await addPickTag('ca', ['cats', 'cartoon']);

    expect(await answerRandom(batchOf(BATCH))).toEqual(['ca']);
  });

  it("remembers each user's pick tags in this browser", async () => {
    /*
      Scenario: F5
      Given user "bob" added the pick tag "cats"
      When the home page is opened again
      Then its first draw already carries ["cats"], and the button reads "Tags (1)"
      When someone else logs in on this browser and opens the home page
      Then their first draw carries no pick tags, and the button reads "Tags"
    */
    await answerRandom(batchOf(BATCH));
    tagsButton().click();
    await settle();
    await addPickTag('cats');
    await answerRandom(batchOf(BATCH));

    await openHomepage();
    expect(await answerRandom(batchOf(BATCH))).toEqual(['cats']);
    expect(tagsButton().textContent!.trim()).toBe('Tags (1)');

    await logInAs(anAdmin('alice'));
    await openHomepage();
    expect(await answerRandom(batchOf(BATCH))).toEqual([]);
    expect(tagsButton().textContent!.trim()).toBe('Tags');
  });

  it('offers to clear the pick tags when nothing matches them', async () => {
    /*
      Scenario: F6 (with pick tags)
      Given the user's pick tags are ["noir"]
      When the draw comes back empty
      Then the random rail says "No videos match these tags." with a "Clear tags" action
      When the user clicks "Clear tags"
      Then the pick tags are emptied and a new draw is asked for with none
      And the button reads "Tags"
    */
    await answerRandom(batchOf(BATCH));
    tagsButton().click();
    await settle();
    await addPickTag('noir');
    await answerRandom();

    expect(emptyNote(RANDOM)).toBe('No videos match these tags.');
    const clear = buttonsIn(RANDOM).find(b => b.textContent!.trim() === 'Clear tags')!;
    clear.click();
    await settle();

    expect(await answerRandom(batchOf(BATCH))).toEqual([]);
    expect(tagsButton().textContent!.trim()).toBe('Tags');
  });

  it('links "More" of each rail to the search sorted like it', async () => {
    /*
      Scenario: F15
      Given the home page shows its rails
      Then "More" on "Last Updated" and on "Most Viewed" link to all videos in that order
    */
    await answerRandom(batchOf(BATCH));
    await answerRails(Object.fromEntries(SORT_OF_RAIL.map(sort => [sort, [aSearchedVideo()]])));

    expect(RAILS.flatMap(moreLinks).map(a => a.getAttribute('href'))).toEqual([
      '/search/videos?sort=LastUpdate',
      '/search/videos?sort=MostViewed',
    ]);
  });

  it('links a top tag to its videos, in a new tab', async () => {
    /*
      Scenario: F15
      Given the top tags hold "cats & dogs"
      Then it links to the videos with that tag, in a new tab
    */
    await answerRandom();
    await answerRails();
    await answerTags(['cats & dogs', 3]);
    const [tag] = tagLinks();

    expect([tag.getAttribute('href'), tag.target]).toEqual(['/search/videos?tag=cats%20%26%20dogs', '_blank']);
  });

  it('refreshes the sorted rails on any change, but redraws the random picks only on a deletion', async () => {
    /*
      Scenario: F7
      Given the home page shows its rails, none holding video "x"
      When "x" is updated, for example edited in another tab
      Then the sorted rails and the tags are asked for again, so "x" can join the rails it now belongs in
      And no new draw is asked for: the random picks stay as they are
      When a migration in this tab finishes moving a file
      Then the same: the sorted rails and the tags again, no new draw
      When video "x" is deleted
      Then the sorted rails, the tags and a new random draw are asked for
      When a whole directory is deleted
      Then the sorted rails, the tags and a new random draw are asked for
    */
    await answerRandom(batchOf(BATCH));
    await answerRails(Object.fromEntries(SORT_OF_RAIL.map(sort => [sort, [aSearchedVideo()]])));
    await answerTags(['cats', 3]);
    const events = TestBed.inject(VideoUpdateEventService);

    events.emitUpdated(['x']);
    await settle();
    expect(pendingDraws()).toBe(0);
    expect((await answerRails()).sort()).toEqual([...SORT_OF_RAIL].sort());
    await answerTags();
    expect(cardsIn(RANDOM)).toEqual(batchOf(BATCH).map(v => v.id));

    events.emitMigrated('local/a', 'local/b');
    await settle();
    expect(pendingDraws()).toBe(0);
    expect((await answerRails()).sort()).toEqual([...SORT_OF_RAIL].sort());
    await answerTags();

    events.emitVideosDeleted(['x']);
    await settle();
    expect(await answerRandom()).toEqual([]);
    expect((await answerRails()).sort()).toEqual([...SORT_OF_RAIL].sort());
    await answerTags();

    events.emitDirectoryDeleted('local/movies');
    await settle();
    expect(await answerRandom()).toEqual([]);
    expect((await answerRails()).sort()).toEqual([...SORT_OF_RAIL].sort());
    await answerTags();
  });
});
