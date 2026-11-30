import { Type } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { ApolloTestingModule } from 'apollo-angular/testing';

import { routes } from './app.routes';
import { Me } from './pages/me/me';
import { Profile } from './pages/me/profile/profile';
import { LibraryList } from './pages/me/library-list/library-list';
import { Settings } from './pages/me/settings/settings';
import { AuthUser } from './core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../testing/apollo-testing';
import { aUser, logInAs } from '../testing/auth-testing';

describe('app routes: the profile page', () => {
  let harness: RouterTestingHarness;

  async function start(user: AuthUser | null) {
    TestBed.configureTestingModule({ imports: [ApolloTestingModule], providers: [provideRouter(routes)] });
    apolloAsInTheApp();
    await logInAs(user);
    harness = await RouterTestingHarness.create();
  }

  const url = () => TestBed.inject(Router).url;
  /** The sub-page open inside the profile page's outlet. */
  const subPage = <T>(component: Type<T>): T | undefined =>
    harness.fixture.debugElement.query(By.directive(component))?.componentInstance;

  it('opens on the profile', async () => {
    /*
      Given an ordinary user is logged in
      When they go to "/me"
      Then they land on "/me/profile"
    */
    await start(aUser());

    await harness.navigateByUrl('/me', Me);

    expect(url()).toBe('/me/profile');
    expect(subPage(Profile)).toBeDefined();
  });

  it.each([
    ['/me/history', 'history'],
    ['/me/loved', 'loved'],
  ] as const)('lets an ordinary user into %s, as their %s list', async (path, list) => {
    /*
      Given an ordinary user is logged in
      When they go to one of their lists
      Then the list page opens, told which list it shows
    */
    await start(aUser());

    await harness.navigateByUrl(path, Me);

    expect(url()).toBe(path);
    expect(subPage(LibraryList)!.list).toBe(list);
  });

  it('lets an ordinary user into their settings', async () => {
    /*
      Given an ordinary user is logged in
      When they go to "/me/settings"
      Then the settings page opens
    */
    await start(aUser());

    await harness.navigateByUrl('/me/settings', Me);

    expect(url()).toBe('/me/settings');
    expect(subPage(Settings)).toBeDefined();
  });

  it('sends a visitor to log in', async () => {
    /*
      Given nobody is logged in
      When a visitor goes to "/me/loved"
      Then they are on the login page, to come back to "/me/loved"
    */
    await start(null);

    await harness.navigateByUrl('/me/loved');

    expect(decodeURIComponent(url())).toBe('/login?returnUrl=/me/loved');
  });
});
