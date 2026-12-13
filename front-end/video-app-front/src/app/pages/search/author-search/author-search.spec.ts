import { Component } from '@angular/core';
import { Location } from '@angular/common';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatAutocompleteHarness } from '@angular/material/autocomplete/testing';
import { MatMenuHarness } from '@angular/material/menu/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { AuthorSearch } from './author-search';
import { AuthorSortOption, GetSuggestionsDocument, SearchAuthorsDocument } from '../../../core/graphql/generated/graphql';
import { VideoUpdateEventService } from '../../../services/video-update-event-service/video-update-event.service';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';

const tick = (ms = 0) => new Promise<void>(resolve => setTimeout(resolve, ms));
/** Suggestions are asked for this long after typing pauses. */
const SUGGESTION_DEBOUNCE = 500;

@Component({ template: '' })
class Blank {}

describe('AuthorSearch', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;

  async function open(url = '/search/authors') {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: 'search/authors', component: AuthorSearch },
          { path: '**', component: Blank },
        ]),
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
  async function answer(authors: [string, number][], { totalCount = authors.length } = {}) {
    const op = apollo.expectOne(SearchAuthorsDocument);
    op.flushData({
      searchAuthors: {
        __typename: 'AuthorSearchResult',
        pagination: { __typename: 'Pagination', size: 20, totalCount, currentPageNumber: 1 },
        authors: authors.map(([name, videoCount]) => ({ __typename: 'Author', name, videoCount })),
      },
    });
    await settle();
    return op.operation.variables['input'];
  }

  const searchedNothing = () => apollo.expectNone(SearchAuthorsDocument);

  const page = () => harness.routeNativeElement!;
  const url = () => decodeURIComponent(TestBed.inject(Router).url);
  const nameInput = () => page().querySelector<HTMLInputElement>('input[aria-label="Author name"]')!;
  const searchButton = () => page().querySelector<HTMLButtonElement>('button[aria-label="Search"]')!;
  const sortShown = () => page().querySelector('button[aria-label^="Sort by"]')!.getAttribute('aria-label');
  const results = () => [...page().querySelectorAll<HTMLAnchorElement>('li a')];
  const pageButton = (n: number) =>
    [...page().querySelectorAll<HTMLButtonElement>('app-pagination button')].find(b => b.textContent!.trim() === String(n))!;

  async function type(value: string) {
    nameInput().value = value;
    nameInput().dispatchEvent(new Event('input'));
    await settle();
  }

  async function pressEnter() {
    nameInput().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    await settle();
  }

  const sortMenu = () => TestbedHarnessEnvironment.loader(harness.fixture).getHarness(MatMenuHarness.with({ selector: '[aria-label^="Sort by"]' }));

  async function sortBy(label: string) {
    await (await sortMenu()).clickItem({ text: label });
    await settle();
  }

  it('needs a name to search', async () => {
    /*
      Scenario: F9
      Given the author search is opened
      Then nothing is searched and the search button is disabled
      When the user types spaces, or a 201-character name
      Then the button is still disabled, and Enter searches nothing
      When the user types "ann"
      Then the button is enabled
    */
    await open();
    expect(searchButton().disabled).toBe(true);

    for (const refused of ['   ', 'x'.repeat(201)]) {
      await type(refused);
      expect(searchButton().disabled).toBe(true);
      await pressEnter();
    }
    searchedNothing();

    await type('ann');
    expect(searchButton().disabled).toBe(false);
  });

  it('lists the authors found, each in bold with their number of videos, linking to their page', async () => {
    /*
      Scenario: F9
      Given the user types " ann " and clicks search
      Then "ann" is searched, the most recently updated authors first
      When "Anna" with 12 videos and "Joanne B" with 1 are found
      Then both are listed, names in bold above "12 videos" and "1 video"
      And each opens their author page in this tab
    */
    await open();
    await type(' ann ');
    searchButton().click();
    await settle();

    expect(url()).toBe('/search/authors?name=ann&sort=LastUpdate&page=1');
    expect(await answer([['Anna', 12], ['Joanne B', 1]])).toEqual({
      keyword: 'ann', sortBy: AuthorSortOption.LastUpdate, currentPageNumber: 1,
    });
    expect(results().map(a => [a.querySelector('strong')!.textContent!.trim(), a.querySelector('small')!.textContent!.trim()]))
      .toEqual([['Anna', '12 videos'], ['Joanne B', '1 video']]);
    expect(results().map(a => [a.getAttribute('href'), a.target])).toEqual([['/author/Anna', ''], ['/author/Joanne%20B', '']]);
  });

  it('restores the search from the URL, and falls back to the defaults on nonsense', async () => {
    /*
      Given a URL with name "ann", sorted by name, page 2
      When the page is opened on it
      Then exactly that is searched, and the field and the sort show it
      When the URL has a sort and a page that mean nothing
      Then the last updated authors are searched, from page 1
    */
    await open('/search/authors?name=ann&sort=Name&page=2');
    expect(await answer([['Anna', 1]], { totalCount: 25 })).toEqual({ keyword: 'ann', sortBy: AuthorSortOption.Name, currentPageNumber: 2 });
    expect([nameInput().value, sortShown()]).toEqual(['ann', 'Sort by: Name']);
    const menu = await sortMenu();
    await menu.open();
    expect(await Promise.all((await menu.getItems()).map(item => item.getText()))).toEqual(['Last Updated', 'Name']);

    await harness.navigateByUrl('/search/authors?name=ann&sort=MostViewed&page=x');
    await settle();
    expect(await answer([['Anna', 1]])).toEqual({ keyword: 'ann', sortBy: AuthorSortOption.LastUpdate, currentPageNumber: 1 });
  });

  it('sorts at once, keeping the page, and remembers a sort picked before any search', async () => {
    /*
      Given the author search is opened
      When the user sorts by name
      Then nothing is searched yet
      When the user searches "ann"
      Then "ann" is searched by name
      When page 2 is shown, the user empties the field and sorts by last updated
      Then "ann" is still what is searched, last updated first, on page 2
    */
    await open();
    await sortBy('Name');
    searchedNothing();

    await type('ann');
    await pressEnter();
    expect(await answer([['Anna', 1]], { totalCount: 25 })).toMatchObject({ keyword: 'ann', sortBy: AuthorSortOption.Name });

    pageButton(2).click();
    await settle();
    expect(await answer([['Zann', 1]], { totalCount: 25 })).toMatchObject({ currentPageNumber: 2 });
    await type('');
    await sortBy('Last Updated');
    expect(await answer([['Zann', 1]], { totalCount: 25 })).toEqual({
      keyword: 'ann', sortBy: AuthorSortOption.LastUpdate, currentPageNumber: 2,
    });
  });

  it('suggests authors but not Unknown, and searches the one picked at once', async () => {
    /*
      Scenario: F9
      Given the user typed "n" and the backend suggests "Unknown" and "Ann"
      Then only "Ann" is suggested
      When the user picks it
      Then "Ann" is searched
    */
    await open();
    const autocomplete = await TestbedHarnessEnvironment.loader(harness.fixture).getHarness(MatAutocompleteHarness);
    await autocomplete.enterText('n');
    await settle(SUGGESTION_DEBOUNCE + 50);
    apollo.expectOne(GetSuggestionsDocument).flushData({ getSuggestions: ['Unknown', 'Ann'] });
    await settle();

    expect(await Promise.all((await autocomplete.getOptions()).map(o => o.getText()))).toEqual(['Ann']);
    await autocomplete.selectOption({ text: 'Ann' });
    await settle();

    expect(await answer([['Ann', 3]])).toMatchObject({ keyword: 'Ann' });
  });

  it('says when no author matches or the search failed', async () => {
    /*
      Given a search that finds no author
      Then it says "No authors found"
      Given instead a search that fails
      Then it says "Failed to load search results"
      When the user clicks search again without changing anything
      Then the same search is sent again
    */
    await open('/search/authors?name=zzz');
    await answer([]);
    expect(page().textContent).toContain('No authors found');

    await sortBy('Name');
    apollo.expectOne(SearchAuthorsDocument).networkError(new Error('down'));
    await settle();
    expect(page().textContent).toContain('Failed to load search results');

    searchButton().click();
    await settle();
    expect(await answer([])).toMatchObject({ keyword: 'zzz' });
  });

  it('searches again when any video changes, and leaves a page that is gone', async () => {
    /*
      Scenario: F10 (authors)
      Given page 1 of the authors matching "ann" was shown, then page 2
      When a video is changed elsewhere and only one page of authors remains
      Then page 1 is opened in its place
      When the user goes back
      Then page 1 is shown, not page 2 again
    */
    await open('/search/authors?name=ann&page=1');
    await answer([['Anna', 1]], { totalCount: 21 });
    pageButton(2).click();
    await settle();
    await answer([['Zann', 1]], { totalCount: 21 });

    TestBed.inject(VideoUpdateEventService).emitUpdated(['x']);
    await settle();
    await answer([], { totalCount: 20 });
    expect(url()).toBe('/search/authors?name=ann&page=1');
    await answer([['Anna', 1]], { totalCount: 20 });

    TestBed.inject(Location).back();
    await settle(10);
    expect(url()).toBe('/search/authors?name=ann&page=1');
  });
});
