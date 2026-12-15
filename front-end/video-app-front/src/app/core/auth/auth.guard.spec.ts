import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { authGuard, guestGuard } from './auth.guard';
import { ADMIN_ONLY } from '@core/constants/auth';
import { AuthService } from './auth.service';
import { MeDocument, Role } from '@core/graphql/generated/graphql';
import { apolloAsInTheApp } from '@testing/apollo-testing';

@Component({ template: '' })
class Blank {}

const alice = { __typename: 'AuthUser', id: 'u1', username: 'alice', role: Role.Admin };
const bob = { __typename: 'AuthUser', id: 'u2', username: 'bob', role: Role.User };

describe('route guards', () => {
  let router: Router;
  let apollo: ApolloTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        // The same shape as app.routes: one guarded parent over every page but the login page.
        provideRouter([
          { path: 'login', canActivate: [guestGuard], component: Blank },
          {
            path: '',
            canActivateChild: [authGuard],
            children: [
              { path: 'home', component: Blank },
              { path: 'search', component: Blank },
              { path: 'file-browser', component: Blank, data: ADMIN_ONLY },
              { path: 'management', component: Blank, data: ADMIN_ONLY },
            ],
          },
        ]),
      ],
    });
    apollo = apolloAsInTheApp();
    router = TestBed.inject(Router);
  });

  async function loggedInAs(me: object | null) {
    const loaded = TestBed.inject(AuthService).load();
    apollo.expectOne(MeDocument).flush({ data: { me } });
    await loaded;
  }

  async function open(url: string) {
    await router.navigateByUrl(url);
    return decodeURIComponent(router.url);
  }

  describe('authGuard', () => {
    it('lets a logged-in user into an ordinary page', async () => {
      /*
        Given "bob" (user) is logged in
        When he opens "/search"
        Then he is on "/search"
      */
      await loggedInAs(bob);

      expect(await open('/search')).toBe('/search');
    });

    it('sends a visitor to log in, remembering where they were going', async () => {
      /*
        Given nobody is logged in
        When someone opens "/search?title=cat"
        Then they are on "/login?returnUrl=/search?title=cat"
      */
      await loggedInAs(null);

      expect(await open('/search?title=cat')).toBe('/login?returnUrl=/search?title=cat');
    });

    it('lets an admin into an admin page', async () => {
      /*
        Given "alice" (admin) is logged in
        When she opens "/file-browser"
        Then she is on "/file-browser"
      */
      await loggedInAs(alice);

      expect(await open('/file-browser')).toBe('/file-browser');
    });

    it('sends an ordinary user away from an admin page to the home page', async () => {
      /*
        Given "bob" (user) is logged in
        When he opens "/management"
        Then he is on "/home"
      */
      await loggedInAs(bob);

      expect(await open('/management')).toBe('/home');
    });

    it('sends a visitor to log in from an admin page rather than home', async () => {
      /*
        Given nobody is logged in
        When someone opens "/file-browser"
        Then they are on "/login?returnUrl=/file-browser"
      */
      await loggedInAs(null);

      expect(await open('/file-browser')).toBe('/login?returnUrl=/file-browser');
    });
  });

  describe('guestGuard', () => {
    it('shows the login page to a visitor', async () => {
      /*
        Given nobody is logged in
        When someone opens "/login"
        Then they are on "/login"
      */
      await loggedInAs(null);

      expect(await open('/login')).toBe('/login');
    });

    it('sends a logged-in user from the login page to the home page', async () => {
      /*
        Given "bob" (user) is logged in
        When he opens "/login"
        Then he is on "/home"
      */
      await loggedInAs(bob);

      expect(await open('/login')).toBe('/home');
    });
  });
});
