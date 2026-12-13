import { Location } from '@angular/common';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatMenuHarness } from '@angular/material/menu/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { SearchAuthorsDocument, SearchVideosDocument } from '../../../core/graphql/generated/graphql';
import { HttpClientService } from '../../../services/Http-client-service/Http-client.service';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { aUser, logInAs } from '../../../../testing/auth-testing';
import { FakeThumbnails } from '../../../../testing/thumbnail-fixtures';
import { routes } from '../../../app.routes';

const tick = (ms = 0) => new Promise<void>(resolve => setTimeout(resolve, ms));

describe('SearchModeSelect', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;

  async function open(url: string) {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [provideRouter(routes), { provide: HttpClientService, useValue: new FakeThumbnails() }],
    });
    apollo = apolloAsInTheApp();
    await logInAs(aUser());
    // As the app does on start: without it the router ignores the back button.
    TestBed.inject(Router).setUpLocationChangeListener();
    harness = await RouterTestingHarness.create(url);
    await settle();
  }

  async function settle(ms = 10) {
    await tick(ms);
    harness.detectChanges();
    await harness.fixture.whenStable();
  }

  const page = () => harness.fixture.nativeElement as HTMLElement;
  const url = () => TestBed.inject(Router).url;
  const mode = () => page().querySelector('button[aria-label^="Search for"]')!.getAttribute('aria-label');
  const modes = () => TestbedHarnessEnvironment.loader(harness.fixture)
    .getHarness(MatMenuHarness.with({ selector: '[aria-label^="Search for"]' }));
  const field = (label: string) => page().querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!;

  async function switchTo(mode: string) {
    await (await modes()).clickItem({ text: mode });
    await settle();
  }

  it('switches between searching videos and authors, starting afresh, and back returns to the search left', async () => {
    /*
      Scenario: F8
      Given the videos by "bob" are shown, and the user typed title "cat" without searching
      Then the mode reads "Videos", with "Authors" to pick
      When the user picks "Authors"
      Then the author search opens with nothing filled in, its mode reads "Authors", and no author is searched
      When the user goes back
      Then the videos by "bob" are searched again
      When the user picks "Authors", then "Videos"
      Then the video search opens with nothing filled in
    */
    await open('/search/videos?author=bob');
    apollo.match(SearchVideosDocument);
    field('Title').value = 'cat';
    field('Title').dispatchEvent(new Event('input'));
    await settle();
    expect(mode()).toBe('Search for: Videos');
    const menu = await modes();
    await menu.open();
    expect(await Promise.all((await menu.getItems()).map(item => item.getText()))).toEqual(['Videos', 'Authors']);
    await menu.close();

    await switchTo('Authors');
    expect(url()).toBe('/search/authors');
    expect(mode()).toBe('Search for: Authors');
    expect(field('Author name').value).toBe('');
    apollo.expectNone(SearchAuthorsDocument);

    TestBed.inject(Location).back();
    await settle();
    expect(url()).toBe('/search/videos?author=bob');
    expect([field('Author').value, field('Title').value]).toEqual(['bob', '']);

    await switchTo('Authors');
    await switchTo('Videos');
    expect(url()).toBe('/search/videos');
    expect([field('Author').value, field('Title').value]).toEqual(['', '']);
  });
});
