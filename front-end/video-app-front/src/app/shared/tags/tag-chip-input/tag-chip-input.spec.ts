import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { TestKey } from '@angular/cdk/testing';
import { MatAutocompleteHarness } from '@angular/material/autocomplete/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { TagChipInput } from './tag-chip-input';
import { GetSuggestionsDocument, RelatedTagsDocument } from '@core/graphql/generated/graphql';
import { apolloAsInTheApp } from '@testing/apollo-testing';

const tick = (ms = 0) => new Promise<void>(resolve => setTimeout(resolve, ms));
/** Tag suggestions are asked for this long after typing pauses. */
const SUGGESTION_DEBOUNCE = 500;

const withNames = (...names: string[]) => names.map(name => ({ __typename: 'VideoTag', name }));

describe('TagChipInput', () => {
  let fixture: ComponentFixture<TagChipInput>;
  let apollo: ApolloTestingController;
  let rejected: string[];

  async function showTags(tags: string[], disallowed: string[] = []) {
    TestBed.configureTestingModule({ imports: [ApolloTestingModule] });
    apollo = apolloAsInTheApp();
    fixture = TestBed.createComponent(TagChipInput);
    fixture.componentRef.setInput('value', tags);
    fixture.componentRef.setInput('disallowed', disallowed);
    rejected = [];
    fixture.componentInstance.rejected.subscribe(tag => rejected.push(tag));
    await settle();
  }

  async function settle() {
    await tick();
    await fixture.whenStable();
  }

  const element = () => fixture.nativeElement as HTMLElement;
  const input = () => element().querySelector('input')!;
  const tags = () => fixture.componentInstance.value();

  async function type(text: string) {
    input().value = text;
    input().dispatchEvent(new Event('input'));
    await settle();
  }

  /** Types the text and lets its suggestions arrive, which is when Enter is taken. */
  async function typeAndAnswer(text: string, suggestions: string[] = []) {
    await type(text);
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.match(GetSuggestionsDocument).forEach(op => op.flushData({ getSuggestions: suggestions }));
    await settle();
  }

  async function pressEnter() {
    input().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    await settle();
  }

  async function enter(text: string, suggestions: string[] = []) {
    await typeAndAnswer(text, suggestions);
    await pressEnter();
  }

  it('adds the typed tag on Enter, trimmed, and clears the input', async () => {
    /*
      Given the list holds "a"
      When the user types "  b  ", its suggestions arrive and the user presses Enter
      Then the list holds "a" and "b", and the input is empty
    */
    await showTags(['a']);

    await enter('  b  ');

    expect(tags()).toEqual(['a', 'b']);
    expect(input().value).toBe('');
  });

  it('adds a tag picked from the suggestions', async () => {
    /*
      Given the user types "ca" and the suggestions are "cat" and "car"
      When the user picks "car"
      Then the list holds "car"
    */
    await showTags([]);
    const autocomplete = await TestbedHarnessEnvironment.loader(fixture).getHarness(MatAutocompleteHarness);

    await autocomplete.enterText('ca');
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['cat', 'car'] });
    await settle();
    await autocomplete.selectOption({ text: 'car' });
    await settle();

    expect(tags()).toEqual(['car']);
  });

  it('suggests the most common tags of the library while nothing is typed', async () => {
    /*
      Given the parent names no videos to relate the tags to
      When nothing is typed
      Then the most common tags of the library are asked for and suggested
      When the user picks "beach"
      Then the list holds "beach"
    */
    await showTags(['a']);
    await tick(SUGGESTION_DEBOUNCE + 50);
    const op = apollo.expectOne(RelatedTagsDocument);
    expect(op.operation.variables['input']).toEqual({
      tags: [], author: { keyWord: undefined }, titleKeyword: { keyWord: undefined },
    });
    op.flushData({ relatedTags: withNames('beach', 'sea') });
    await settle();

    const autocomplete = await TestbedHarnessEnvironment.loader(fixture).getHarness(MatAutocompleteHarness);
    await autocomplete.focus();
    const options = await Promise.all((await autocomplete.getOptions()).map(option => option.getText()));
    expect(options).toEqual(['beach', 'sea']);
    await autocomplete.selectOption({ text: 'beach' });
    await settle();

    expect(tags()).toEqual(['a', 'beach']);
  });

  /** The options the panel lists, opened by focusing the input. */
  async function offered(): Promise<string[]> {
    const autocomplete = await TestbedHarnessEnvironment.loader(fixture).getHarness(MatAutocompleteHarness);
    await autocomplete.focus();
    const options = await Promise.all((await autocomplete.getOptions()).map(option => option.getText()));
    return options.map(text => text.replace(/\s+/g, ' ').trim());
  }

  /** The headings in the panel, which must be open. */
  async function headings(): Promise<string[]> {
    const autocomplete = await TestbedHarnessEnvironment.loader(fixture).getHarness(MatAutocompleteHarness);
    return Promise.all((await autocomplete.getOptionGroups()).map(group => group.getLabelText()));
  }

  it('heads the tags it recommends while nothing is typed, and only those', async () => {
    /*
      Given nothing is typed and the recommended tags have not arrived
      Then there is no heading
      When "beach" and "sea" arrive
      Then they are listed under the heading "You might be looking for"
      When the user types "ca" and the matching tag "cat" arrives
      Then "cat" is suggested without a heading
    */
    await showTags([]);
    await tick(SUGGESTION_DEBOUNCE + 50);
    expect(await offered()).toEqual(['Loading...']);
    expect(await headings()).toEqual([]);

    apollo.expectOne(RelatedTagsDocument).flushData({ relatedTags: withNames('beach', 'sea') });
    await settle();
    expect(await offered()).toEqual(['beach', 'sea']);
    expect(await headings()).toEqual(['You might be looking for']);

    await typeAndAnswer('ca', ['cat']);
    expect(await offered()).toEqual(['cat']);
    expect(await headings()).toEqual([]);
  });

  it('shows no heading when there is no tag to recommend', async () => {
    /*
      Given the library has no tags
      When nothing is typed
      Then the only option says there are no tags to suggest, without a heading
    */
    await showTags([]);
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(RelatedTagsDocument).flushData({ relatedTags: [] });
    await settle();

    expect(await offered()).toEqual(['No tags to suggest']);
    expect(await headings()).toEqual([]);
  });

  it('offers to add the typed text with Enter when no tag matches it', async () => {
    /*
      Given an input that offers to add new tags
      When the user types "zzz", which no tag matches
      Then the only option says there are no tags to suggest, and that Enter adds "zzz"
    */
    await showTags([]);
    fixture.componentRef.setInput('addHint', true);

    await type('zzz');
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: [] });
    await settle();

    expect(await offered()).toEqual(['No tags to suggest Press Enter to add "zzz"']);
  });

  it('says nothing about Enter unless it offers to add new tags', async () => {
    /*
      Given an input that offers to add new tags, nothing typed and the library has no tags
      Then the only option says there are no tags to suggest
      Given instead an input that does not offer to add new tags
      When the user types "zzz", which no tag matches
      Then the only option says there are no tags to suggest, and nothing about Enter
    */
    await showTags([]);
    fixture.componentRef.setInput('addHint', true);
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(RelatedTagsDocument).flushData({ relatedTags: [] });
    await settle();
    expect(await offered()).toEqual(['No tags to suggest']);

    fixture.componentRef.setInput('addHint', false);
    await type('zzz');
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: [] });
    await settle();
    expect(await offered()).toEqual(['No tags to suggest']);
  });

  it('does not add a blank, a duplicate, a too long or one tag too many', async () => {
    /*
      Given the list holds "a"
      When the user enters "   ", "a" and a 31-character tag
      Then the list still holds only "a"
      Given instead the list holds 50 tags
      When the user enters "one-more"
      Then it is not added
    */
    await showTags(['a']);
    for (const typed of ['   ', 'a', 'x'.repeat(31)]) await enter(typed);
    expect(tags()).toEqual(['a']);

    const fifty = Array.from({ length: 50 }, (_, i) => `t${i}`);
    fixture.componentRef.setInput('value', fifty);
    await enter('one-more');
    expect(tags()).toEqual(fifty);
  });

  it('refuses a tag the parent does not accept, and says which', async () => {
    /*
      Given the parent does not accept "todo"
      When the user enters "todo"
      Then "todo" is not added and is reported as rejected
    */
    await showTags([], ['todo']);

    await enter('todo');

    expect(tags()).toEqual([]);
    expect(rejected).toEqual(['todo']);
  });

  it('removes a tag', async () => {
    /*
      Given the list holds "a" and "b"
      When the user removes "a"
      Then the list holds "b"
    */
    await showTags(['a', 'b']);

    element().querySelector<HTMLButtonElement>('button[aria-label="Remove a"]')!.click();
    await settle();

    expect(tags()).toEqual(['b']);
  });

  it('shows the error the parent form reports', async () => {
    /*
      Given the parent form reports "Too many tags"
      Then the input shows "Too many tags"
    */
    await showTags(['a']);

    fixture.componentRef.setInput('errors', [{ kind: 'tags', message: 'Too many tags' }]);
    await settle();

    expect(element().textContent).toContain('Too many tags');
  });

  it.each([
    ['BEACH', ['beach']],
    ['bea', ['beachside', 'beach']],
  ])('adds "%s" as typed on Enter, not a suggestion that fits it', async (typed, suggestions) => {
    /*
      Given the user typed text and its suggestions have arrived
      When the user presses Enter
      Then the typed text itself is added, and the input is empty
    */
    await showTags([]);

    await enter(typed, suggestions);

    expect(tags()).toEqual([typed]);
    expect(input().value).toBe('');
  });

  it('ignores Enter until the suggestions for the text as it is now have arrived', async () => {
    /*
      Given the user typed "ca" and its suggestions "cat" and "car" are shown
      When the user goes on to type "cab" and presses Enter at once
      Then nothing is added and "cab" stays in the input
      When the suggestions for "cab" have been asked for but not arrived, and the user presses Enter
      Then nothing is added
      When they arrive and the user presses Enter
      Then "cab" is added
    */
    await showTags([]);
    await typeAndAnswer('ca', ['cat', 'car']);

    await type('cab');
    await pressEnter();
    expect(tags()).toEqual([]);
    expect(input().value).toBe('cab');

    await tick(SUGGESTION_DEBOUNCE + 50);
    const op = apollo.expectOne(GetSuggestionsDocument);
    await pressEnter();
    expect(tags()).toEqual([]);

    op.flushData({ getSuggestions: ['cabin'] });
    await settle();
    await pressEnter();
    expect(tags()).toEqual(['cab']);
  });

  it('shows it is still looking while the suggestions trail the typing', async () => {
    /*
      Given the user typed "ca" and its suggestions "cat" and "car" are shown
      When the user goes on to type "cab"
      Then the only option says it is loading
      When the suggestions for "cab" arrive, being "cabin"
      Then "cabin" is offered
    */
    await showTags([]);
    await typeAndAnswer('ca', ['cat', 'car']);

    await type('cab');
    expect(await offered()).toEqual(['Loading...']);

    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['cabin'] });
    await settle();
    expect(await offered()).toEqual(['cabin']);
  });

  it('takes Enter at once when the text goes back to one already answered', async () => {
    /*
      Given the user typed "ab" and its suggestions are shown
      When the user types "abc" and goes back to "ab" before typing pauses
      Then no new suggestions are asked for
      And Enter adds "ab"
    */
    await showTags([]);
    await typeAndAnswer('ab', ['abbey']);

    await type('abc');
    await type('ab');
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectNone(GetSuggestionsDocument);

    await pressEnter();
    expect(tags()).toEqual(['ab']);
  });

  it('adds only the highlighted suggestion on Enter', async () => {
    /*
      Given the user typed "ca" and the suggestions are "cat" and "car"
      When the user moves down to "car" and presses Enter
      Then only "car" is added, not the typed "ca"
    */
    await showTags([]);
    const autocomplete = await TestbedHarnessEnvironment.loader(fixture).getHarness(MatAutocompleteHarness);
    await autocomplete.enterText('ca');
    await tick(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['cat', 'car'] });
    await settle();

    const host = await autocomplete.host();
    await host.sendKeys(TestKey.DOWN_ARROW, TestKey.DOWN_ARROW);
    await host.sendKeys(TestKey.ENTER);
    await settle();

    expect(tags()).toEqual(['car']);
  });
});
