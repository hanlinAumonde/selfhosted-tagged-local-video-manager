import { TestBed } from '@angular/core/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';
import { BehaviorSubject, of, Subject } from 'rxjs';

import { VALIDATION_LIMITS } from '@core/constants/validation-limits';
import { CatalogApiService } from './catalog-api.service';
import {
  SearchField,
  GetSuggestionsDocument,
  RelatedTagsDocument,
  GetTopTagsDocument,
  RandomVideosDocument,
} from '@core/graphql/generated/graphql';
import { aSearchedVideo } from '@testing/video-fixtures';
import { apolloAsInTheApp } from '@testing/apollo-testing';
import { record, tick } from '@testing/result-recorder';

const tag = (name: string, count: number) => ({ __typename: 'VideoTag', name, count });

describe('CatalogApiService', () => {
  let service: CatalogApiService;
  let apollo: ApolloTestingController;

  beforeEach(() => {
    vi.useFakeTimers();
    TestBed.configureTestingModule({ imports: [ApolloTestingModule] });
    service = TestBed.inject(CatalogApiService);
    apollo = apolloAsInTheApp();
  });

  afterEach(() => vi.useRealTimers());

  describe('getSuggestionsQuery', () => {
    let typed: Subject<string | null>;

    beforeEach(() => (typed = new Subject<string | null>()));

    const suggestionsFor = (field: SearchField) => record(service.getSuggestionsQuery(typed, field));

    it('asks the backend once for the last keyword typed within the debounce window', async () => {
      /*
        Given suggestions are requested for the Name field
        When the user types "a", "ab" and "abc" less than 500ms apart
        And 500ms pass after the last keystroke
        Then exactly one getSuggestions request is sent, for keyword "abc" and field Name
        And the suggestions it returns are emitted
      */
      const suggestions = suggestionsFor(SearchField.Name);

      typed.next('a');
      await vi.advanceTimersByTimeAsync(300);
      typed.next('ab');
      await vi.advanceTimersByTimeAsync(300);
      typed.next('abc');
      await vi.advanceTimersByTimeAsync(499);
      apollo.verify();
      await vi.advanceTimersByTimeAsync(1);

      const op = apollo.expectOne(GetSuggestionsDocument);
      expect(op.operation.variables['input']).toEqual({ keyword: { keyWord: 'abc' }, suggestionType: SearchField.Name });
      op.flushData({ getSuggestions: ['abcd', 'abcde'] });
      await tick();

      expect(suggestions.results.at(-1)?.data).toEqual(['abcd', 'abcde']);
    });

    it('does not ask again when the keyword settles on the same value', async () => {
      /*
        Given suggestions were already fetched for Author keyword "bob"
        When the user types "bo" and then "bob" again, and 500ms pass
        Then no new request is sent
      */
      const suggestions = suggestionsFor(SearchField.Author);
      typed.next('bob');
      await vi.advanceTimersByTimeAsync(500);
      apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['bobby'] });
      await tick();

      typed.next('bo');
      await vi.advanceTimersByTimeAsync(100);
      typed.next('bob');
      await vi.advanceTimersByTimeAsync(500);

      // A repeat would go to the network under the app's policies: verify() catches it.
      expect(suggestions.results).toHaveLength(1);
      apollo.verify();
    });

    it('offers nothing for an empty Name input without asking the backend', async () => {
      /*
        Given suggestions are requested for the Name field
        When the input is cleared and 500ms pass
        Then an empty suggestion list is emitted
        And no request is sent
      */
      const suggestions = suggestionsFor(SearchField.Name);

      typed.next('');
      await vi.advanceTimersByTimeAsync(500);

      expect(suggestions.results.at(-1)?.data).toEqual([]);
      apollo.verify();
    });

    it('skips keywords longer than the field allows', async () => {
      /*
        Given suggestions are requested for the Tag field
        When the user types a keyword one character longer than the tag length limit and 500ms pass
        Then no request is sent
      */
      const suggestions = suggestionsFor(SearchField.Tag);

      typed.next('x'.repeat(VALIDATION_LIMITS.TAG_MAX_LENGTH + 1));
      await vi.advanceTimersByTimeAsync(500);

      expect(suggestions.results).toEqual([]);
      apollo.verify();
    });

    it('drops the answer for a keyword the user has already typed past', async () => {
      /*
        Given a getSuggestions request for keyword "ab" is still pending
        When the user types "abc" and 500ms pass
        And the backend answers both requests
        Then only the suggestions for "abc" are emitted
      */
      const suggestions = suggestionsFor(SearchField.Name);
      typed.next('ab');
      await vi.advanceTimersByTimeAsync(500);
      const stale = apollo.expectOne(GetSuggestionsDocument);

      typed.next('abc');
      await vi.advanceTimersByTimeAsync(500);
      const current = apollo.expectOne(GetSuggestionsDocument);
      stale.flushData({ getSuggestions: ['ab-stale'] });
      current.flushData({ getSuggestions: ['abc-current'] });
      await tick();

      expect(suggestions.results.map(r => r.data)).toEqual([['abc-current']]);
    });
  });

  describe('tagSuggestionsQuery', () => {
    it('suggests the related tags while nothing is typed, and the matching ones otherwise', async () => {
      /*
        Given tags are suggested for the videos tagged "sea"
        When nothing is typed
        Then the tags related to "sea" are suggested
        When the videos become those tagged "sea" and "beach"
        Then the tags related to both are asked for at once
        When the user types "ca" and 500ms pass
        Then the tags matching "ca" are suggested
        When the videos become those by "bob"
        Then nothing is asked for while "ca" is still there
        When the input is cleared and 500ms pass
        Then the tags related to "bob" are asked for
      */
      const typed = new Subject<string>();
      const videos = new BehaviorSubject({ tags: ['sea'], author: '', title: '' });
      const suggestions = record(service.tagSuggestionsQuery(typed, videos));
      const askedAbout = () => {
        const op = apollo.expectOne(RelatedTagsDocument);
        op.flushData({ relatedTags: [{ __typename: 'VideoTag', name: 'sun' }] });
        return op.operation.variables['input'];
      };

      typed.next('');
      await vi.advanceTimersByTimeAsync(500);
      expect(askedAbout()).toMatchObject({ tags: ['sea'] });
      await tick();
      expect(suggestions.results.at(-1)?.data).toEqual([{ __typename: 'VideoTag', name: 'sun' }]);

      videos.next({ tags: ['sea', 'beach'], author: '', title: '' });
      expect(askedAbout()).toMatchObject({ tags: ['sea', 'beach'] });

      typed.next('ca');
      await vi.advanceTimersByTimeAsync(500);
      const op = apollo.expectOne(GetSuggestionsDocument);
      expect(op.operation.variables['input']).toEqual({ keyword: { keyWord: 'ca' }, suggestionType: SearchField.Tag });
      op.flushData({ getSuggestions: ['cat', 'car'] });
      await tick();
      expect(suggestions.results.at(-1)?.data).toEqual([{ name: 'cat' }, { name: 'car' }]);

      videos.next({ tags: [], author: 'bob', title: '' });
      await vi.advanceTimersByTimeAsync(500);
      apollo.verify();

      typed.next('');
      await vi.advanceTimersByTimeAsync(500);
      expect(askedAbout()).toMatchObject({ tags: [], author: { keyWord: 'bob' } });
    });

    it('tells which text each set of suggestions answers', async () => {
      /*
        Given tags are suggested for the whole library
        When nothing is typed and the related tags arrive
        Then they answer ""
        When the user types "ca", 500ms pass and the matching tags arrive
        Then they answer "ca"
      */
      const typed = new Subject<string>();
      const suggestions = record(service.tagSuggestionsQuery(typed, of({ tags: [], author: '', title: '' })));

      typed.next('');
      await vi.advanceTimersByTimeAsync(500);
      apollo.expectOne(RelatedTagsDocument).flushData({ relatedTags: [{ __typename: 'VideoTag', name: 'sun' }] });
      await tick();
      expect(suggestions.results.at(-1)).toMatchObject({ keyword: '', data: [{ name: 'sun' }] });

      typed.next('ca');
      await vi.advanceTimersByTimeAsync(500);
      apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['cat'] });
      await tick();
      expect(suggestions.results.at(-1)).toMatchObject({ keyword: 'ca', data: [{ name: 'cat' }] });
    });
  });

  it('drops tags without a name or count and applies the limit', async () => {
    /*
      Given the backend returns five tags, one without a name and one with a zero count
      When getTopTagsQuery(2) is subscribed
      Then the data holds only the first two complete tags, in the backend's order
    */
    const tags = record(service.getTopTagsQuery(2));
    await tick();

    apollo.expectOne(GetTopTagsDocument).flushData({
      getTopTags: [tag('', 9), tag('4k', 8), tag('unused', 0), tag('todo', 5), tag('hd', 3)],
    });
    await tick();

    expect(tags.results.at(-1)?.data).toEqual([tag('4k', 8), tag('todo', 5)]);
  });

  it('draws a fresh random batch every time, never answering from the cache', async () => {
    /*
      Given the backend answers a draw with pick tag "cats" with videos "a" and "b"
      When randomVideosQuery(["cats"]) is subscribed
      Then the request carries pick tags ["cats"]
      And the data is the list of videos "a" and "b"
      When the same draw is subscribed again
      Then the backend is asked again, and its new answer "c" is the data
    */
    const first = record(service.randomVideosQuery(['cats']));
    await tick();
    const request = apollo.expectOne(RandomVideosDocument);
    expect(request.operation.variables['input']).toEqual({ tags: ['cats'] });
    request.flushData({ randomVideos: [aSearchedVideo({ id: 'a' }), aSearchedVideo({ id: 'b' })] });
    await tick();
    expect(first.results.map(r => r.data?.map(v => v.id))).toEqual([['a', 'b']]);

    const second = record(service.randomVideosQuery(['cats']));
    await tick();
    apollo.expectOne(RandomVideosDocument).flushData({ randomVideos: [aSearchedVideo({ id: 'c' })] });
    await tick();
    expect(second.results.map(r => r.data?.map(v => v.id))).toEqual([['c']]);
  });
});
