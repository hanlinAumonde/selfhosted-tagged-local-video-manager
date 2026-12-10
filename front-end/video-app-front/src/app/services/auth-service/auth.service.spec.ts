import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { Apollo } from 'apollo-angular';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { AuthService, PAGE_RELOAD } from './auth.service';
import { environment } from '../../../environments/environment';
import { PageStateService } from '../Page-state-service/page-state.service';
import { ToastService } from '../toast-service/toast.service';
import { ToastType } from '../../shared/models/toast.model';
import { GRAPHQL_WS_CLIENT } from '../../core/graphql/ws-client';
import {
  ChangePasswordDocument,
  ChangeUsernameDocument,
  LoginDocument,
  LogoutDocument,
  MeDocument,
  Role,
} from '../../core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../../../testing/apollo-testing';

/** Apollo hands results to subscribers asynchronously. */
const tick = () => new Promise<void>(resolve => setTimeout(resolve));

@Component({ template: '' })
class Blank {}

const alice = { __typename: 'AuthUser', id: 'u1', username: 'alice', role: Role.Admin };
const bob = { __typename: 'AuthUser', id: 'u2', username: 'bob', role: Role.User };

const codedError = (code: string, message = code) => ({ message, extensions: { code } });

describe('AuthService', () => {
  let auth: AuthService;
  let apollo: ApolloTestingController;
  let router: Router;
  let terminate: ReturnType<typeof vi.fn>;
  let reload: ReturnType<typeof vi.fn>;
  /** Another tab of the app, on the real channel. */
  let otherTab: BroadcastChannel;
  let heardByOtherTab: unknown[];

  beforeEach(() => {
    terminate = vi.fn();
    reload = vi.fn();
    heardByOtherTab = [];
    otherTab = new BroadcastChannel(environment.authChannel);
    otherTab.onmessage = e => heardByOtherTab.push(e.data);
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([{ path: '**', component: Blank }]),
        // The socket itself is outside the app; only the call that drops it is its contract.
        { provide: GRAPHQL_WS_CLIENT, useValue: { terminate } },
        // A real reload would end the test run; the call is the whole contract.
        { provide: PAGE_RELOAD, useValue: reload },
      ],
    });
    apollo = apolloAsInTheApp();
    auth = TestBed.inject(AuthService);
    router = TestBed.inject(Router);
  });

  afterEach(() => {
    otherTab.close();
    apollo.verify();
    sessionStorage.clear();
    localStorage.clear();
  });

  /** Waits until `done` holds; channel messages arrive on a later turn of the event loop. */
  async function until(done: () => boolean) {
    for (let i = 0; i < 50 && !done(); i++) await new Promise(resolve => setTimeout(resolve, 5));
    expect(done()).toBe(true);
  }

  /** Gives a message that should change nothing the time it would have taken to arrive. */
  const quietly = () => new Promise(resolve => setTimeout(resolve, 50));

  async function loadAs(me: object | null) {
    const loaded = auth.load();
    apollo.expectOne(MeDocument).flush({ data: { me } });
    await loaded;
  }

  async function loginAs(user: object, rememberMe = true) {
    const result = auth.login('alice', 'secret', rememberMe);
    await tick();
    apollo.expectOne(LoginDocument).flush({ data: { login: user } });
    return result;
  }

  async function logout(answer: object = { data: { logout: true } }) {
    const done = auth.logout();
    await tick();
    apollo.expectOne(LogoutDocument).flush(answer);
    await done;
  }

  /** Puts something in the Apollo cache, as an earlier query for someone would have. */
  function cacheSomething() {
    TestBed.inject(Apollo).client.writeQuery({ query: MeDocument, data: { me: bob } });
    expect(TestBed.inject(Apollo).client.extract()).not.toEqual({});
  }

  const cacheContents = () => TestBed.inject(Apollo).client.extract();

  /** The path the router is on, and the returnUrl it carries, decoded. */
  function location() {
    const tree = router.parseUrl(router.url);
    return { path: '/' + tree.root.children['primary']?.segments.map(s => s.path).join('/'), returnUrl: tree.queryParams['returnUrl'] };
  }

  describe('load', () => {
    it('knows who is logged in once the app has started', async () => {
      /*
        Given the backend says "alice" (admin) is logged in
        When the app loads the current user
        Then the current user is "alice"
        And she counts as an admin
      */
      await loadAs(alice);

      expect(auth.currentUser()).toEqual({ id: 'u1', username: 'alice', role: Role.Admin });
      expect(auth.isAdmin()).toBe(true);
    });

    it('knows an ordinary user is not an admin', async () => {
      /*
        Given the backend says "bob" (user) is logged in
        When the app loads the current user
        Then the current user is "bob"
        And he does not count as an admin
      */
      await loadAs(bob);

      expect(auth.currentUser()?.username).toBe('bob');
      expect(auth.isAdmin()).toBe(false);
    });

    it('knows nobody is logged in when the backend says so', async () => {
      /*
        Given the backend answers "me" with null
        When the app loads the current user
        Then there is no current user
      */
      await loadAs(null);

      expect(auth.currentUser()).toBeNull();
      expect(auth.isAdmin()).toBe(false);
    });

    it('starts the app without a user when the backend cannot tell', async () => {
      /*
        Given the backend answers "me" with an AUTH_UNAVAILABLE error
        When the app loads the current user
        Then loading still finishes, so the app is not stuck before its first page
        And there is no current user
      */
      const loaded = auth.load();
      apollo.expectOne(MeDocument).flush({ data: { me: null }, errors: [codedError('AUTH_UNAVAILABLE')] });

      await expect(loaded).resolves.toBeUndefined();
      expect(auth.currentUser()).toBeNull();
    });
  });

  describe('login', () => {
    it('logs in and becomes the user the backend returned', async () => {
      /*
        Given nobody is logged in
        When "alice" logs in with her password and remember-me checked
        Then the login mutation is sent with "alice", the password and rememberMe true
        And the current user is "alice"
      */
      const result = auth.login('alice', 'secret', true);
      await tick();
      const op = apollo.expectOne(LoginDocument);
      expect(op.operation.variables).toEqual({ username: 'alice', password: 'secret', rememberMe: true });
      op.flush({ data: { login: alice } });

      expect(await result).toEqual({ ok: true });
      expect(auth.currentUser()).toEqual({ id: 'u1', username: 'alice', role: Role.Admin });
    });

    it("forgets the previous person's cached data and reconnects the websocket", async () => {
      /*
        Given the Apollo cache holds data fetched for the previous person
        When "alice" logs in
        Then the cache is empty
        And the websocket connection is closed, so the next subscription handshakes as alice
      */
      cacheSomething();

      await loginAs(alice);

      expect(cacheContents()).toEqual({});
      expect(terminate).toHaveBeenCalledOnce();
    });

    it('reports the reason a login was refused', async () => {
      /*
        Given the backend refuses the login with "Invalid username or password"
        When "alice" logs in
        Then the login reports "Invalid username or password"
        And there is still no current user
      */
      const result = auth.login('alice', 'wrong', false);
      await tick();
      apollo.expectOne(LoginDocument).flush({ data: null, errors: [{ message: 'Invalid username or password' }] });

      expect(await result).toEqual({ ok: false, message: 'Invalid username or password' });
      expect(auth.currentUser()).toBeNull();
      expect(terminate).not.toHaveBeenCalled();
    });
  });

  describe('account changes', () => {
    beforeEach(async () => loadAs(alice));

    it('renames the current user to the name the backend stored', async () => {
      /*
        Given "alice" is logged in
        When she changes her username to " alicia " and the backend answers "alicia"
        Then the change succeeds
        And the current user is "alicia", with the same id and role
      */
      const result = auth.changeUsername(' alicia ');
      await tick();
      const op = apollo.expectOne(ChangeUsernameDocument);
      expect(op.operation.variables).toEqual({ username: ' alicia ' });
      op.flushData({ changeUsername: { ...alice, username: 'alicia' } });

      expect(await result).toEqual({ ok: true });
      expect(auth.currentUser()).toEqual({ id: 'u1', username: 'alicia', role: Role.Admin });
    });

    it('keeps the name and reports why a rename was refused', async () => {
      /*
        Given "alice" is logged in
        When the backend refuses her rename with "Username is already taken"
        Then the change reports "Username is already taken"
        And she is still "alice"
      */
      const result = auth.changeUsername('bob');
      await tick();
      apollo.expectOne(ChangeUsernameDocument).flush({ data: null, errors: [{ message: 'Username is already taken' }] });

      expect(await result).toEqual({ ok: false, message: 'Username is already taken' });
      expect(auth.currentUser()?.username).toBe('alice');
    });

    it('changes the password', async () => {
      /*
        Given "alice" is logged in
        When she changes her password from "old-secret" to "new-secret"
        Then the backend is asked with both, and the change succeeds
      */
      const result = auth.changePassword('old-secret', 'new-secret');
      await tick();
      const op = apollo.expectOne(ChangePasswordDocument);
      expect(op.operation.variables).toEqual({ currentPassword: 'old-secret', newPassword: 'new-secret' });
      op.flushData({ changePassword: true });

      expect(await result).toEqual({ ok: true });
    });

    it('reports why a password change was refused', async () => {
      /*
        Given "alice" is logged in
        When the backend refuses her password change with "Current password is incorrect"
        Then the change reports "Current password is incorrect"
      */
      const result = auth.changePassword('wrong', 'new-secret');
      await tick();
      apollo.expectOne(ChangePasswordDocument).flush({ data: null, errors: [{ message: 'Current password is incorrect' }] });

      expect(await result).toEqual({ ok: false, message: 'Current password is incorrect' });
    });
  });

  describe('logout', () => {
    beforeEach(async () => {
      await loadAs(alice);
      await router.navigateByUrl('/home');
    });

    it('logs out and leaves for the login page', async () => {
      /*
        Given "alice" is logged in on the home page
        When she logs out
        Then the logout mutation is sent
        And there is no current user
        And the app is on the login page
      */
      await logout();

      expect(auth.currentUser()).toBeNull();
      expect(location().path).toBe('/login');
    });

    it("clears what this tab kept for alice but keeps the tab's other settings", async () => {
      /*
        Given "alice" is logged in, this tab kept her search state, the theme is saved in localStorage
        And the Apollo cache holds her data
        When she logs out
        Then the tab state is gone and the cache is empty
        And the websocket connection is closed
        And the saved theme is still there
      */
      const states = TestBed.inject(PageStateService);
      states.setState('search', { title: 'cat' }, 'tab');
      localStorage.setItem('app-theme', 'dark');
      cacheSomething();

      await logout();

      expect(states.takeState('search', 'tab')).toBeUndefined();
      expect(cacheContents()).toEqual({});
      expect(terminate).toHaveBeenCalledOnce();
      expect(localStorage.getItem('app-theme')).toBe('dark');
    });

    it('still logs out locally when the session was already gone', async () => {
      /*
        Given "alice" is logged in but her session has expired on the backend
        When she logs out and the mutation fails with UNAUTHENTICATED
        Then there is no current user
        And the app is on the login page
      */
      await logout({ data: null, errors: [codedError('UNAUTHENTICATED')] });

      expect(auth.currentUser()).toBeNull();
      expect(location().path).toBe('/login');
    });
  });

  describe('redirectToLogin', () => {
    beforeEach(async () => {
      await loadAs(alice);
    });

    it('sends the user to the login page with the page they were on', async () => {
      /*
        Given "alice" is on "/search?title=cat"
        When her session turns out to be gone
        Then there is no current user
        And the app is on "/login?returnUrl=/search?title=cat"
      */
      await router.navigateByUrl('/search?title=cat');

      await auth.redirectToLogin();

      expect(auth.currentUser()).toBeNull();
      expect(location()).toEqual({ path: '/login', returnUrl: '/search?title=cat' });
    });

    it('keeps error toasts quiet until the login page is reached', async () => {
      /*
        Given "alice" is on the home page
        When her session turns out to be gone
        Then an error toast shown on the way to the login page is dropped
        When the login page is reached
        Then error toasts are shown again
      */
      const toasts = TestBed.inject(ToastService);
      await router.navigateByUrl('/home');

      const redirected = auth.redirectToLogin();
      toasts.emitNewToast('Batch delete failed', ToastType.Error);
      expect(toasts.toasts()).toEqual([]);

      await redirected;
      toasts.emitNewToast('Request failed', ToastType.Error);
      expect(toasts.toasts().map(t => t.message)).toEqual(['Request failed']);
    });

    it('redirects only once when several requests fail together', async () => {
      /*
        Given "alice" is on "/search?title=cat"
        When three requests fail as unauthenticated one after another
        Then the app is on "/login?returnUrl=/search?title=cat", not on a login page pointing back at itself
      */
      await router.navigateByUrl('/search?title=cat');

      await Promise.all([auth.redirectToLogin(), auth.redirectToLogin(), auth.redirectToLogin()]);

      expect(location()).toEqual({ path: '/login', returnUrl: '/search?title=cat' });
    });

    it('stays on the login page when already there', async () => {
      /*
        Given the app is on "/login?returnUrl=/home"
        When a request fails as unauthenticated
        Then the app is still on "/login?returnUrl=/home"
      */
      await router.navigateByUrl('/login?returnUrl=%2Fhome');

      await auth.redirectToLogin();

      expect(location()).toEqual({ path: '/login', returnUrl: '/home' });
    });
  });

  describe('across tabs', () => {
    it('tells the other tabs when this tab logs out', async () => {
      /*
        Given "alice" is logged in
        When she logs out in this tab
        Then the other tabs hear that the user logged out
      */
      await loadAs(alice);

      await logout();

      await until(() => heardByOtherTab.length > 0);
      expect(heardByOtherTab).toEqual([{ type: 'logout' }]);
    });

    it('tells the other tabs who logged in', async () => {
      /*
        Given nobody is logged in
        When "alice" logs in in this tab
        Then the other tabs hear that "alice" (her id) logged in
      */
      await loginAs(alice);

      await until(() => heardByOtherTab.length > 0);
      expect(heardByOtherTab).toEqual([{ type: 'login', userId: 'u1' }]);
    });

    it('logs out locally, without asking the backend again, when another tab logs out', async () => {
      /*
        Given "alice" is logged in on "/search?title=cat", this tab kept her search state and the cache holds her data
        When another tab says the user logged out
        Then no logout mutation is sent
        And there is no current user, the tab state is gone, the cache is empty and the websocket is closed
        And the app is on "/login?returnUrl=/search?title=cat"
      */
      await loadAs(alice);
      await router.navigateByUrl('/search?title=cat');
      const states = TestBed.inject(PageStateService);
      states.setState('search', { title: 'cat' }, 'tab');
      cacheSomething();

      otherTab.postMessage({ type: 'logout' });

      await until(() => location().path === '/login');
      await tick();
      apollo.expectNone(LogoutDocument);
      expect(auth.currentUser()).toBeNull();
      expect(states.takeState('search', 'tab')).toBeUndefined();
      expect(cacheContents()).toEqual({});
      expect(terminate).toHaveBeenCalledOnce();
      expect(location()).toEqual({ path: '/login', returnUrl: '/search?title=cat' });
    });

    it('learns who logged in when another tab logs in while this one is logged out', async () => {
      /*
        Given nobody is logged in in this tab
        When another tab says "alice" logged in
        Then this tab asks the backend who is logged in
        And the current user is "alice"
      */
      await loadAs(null);

      otherTab.postMessage({ type: 'login', userId: 'u1' });

      // match() takes what it finds off the controller's list, so keep it to answer.
      let asked = apollo.match(MeDocument);
      await until(() => (asked = asked.length ? asked : apollo.match(MeDocument)).length > 0);
      expect(asked).toHaveLength(1);
      asked[0].flush({ data: { me: alice } });
      await until(() => auth.currentUser() !== null);
      expect(auth.currentUser()?.username).toBe('alice');
    });

    it('reloads the page when another tab logs in as someone else', async () => {
      /*
        Given "alice" is logged in
        When another tab says "bob" logged in
        Then the page is reloaded, so every view is rebuilt for bob
      */
      await loadAs(alice);

      otherTab.postMessage({ type: 'login', userId: 'u2' });

      await until(() => reload.mock.calls.length > 0);
      expect(reload).toHaveBeenCalledOnce();
    });

    it('ignores another tab logging in as the same user', async () => {
      /*
        Given "alice" is logged in
        When another tab says "alice" logged in
        Then the page is not reloaded and nothing is asked of the backend
        And the current user is still "alice"
      */
      await loadAs(alice);

      otherTab.postMessage({ type: 'login', userId: 'u1' });
      await quietly();

      expect(reload).not.toHaveBeenCalled();
      apollo.expectNone(MeDocument);
      expect(auth.currentUser()?.username).toBe('alice');
    });
  });

  describe('verifySession', () => {
    it('sends the user to log in when the session turns out to be gone', async () => {
      /*
        Given "alice" is logged in on "/video/v1"
        When the session is checked and the backend says nobody is logged in
        Then the app is on "/login?returnUrl=/video/v1"
      */
      await loadAs(alice);
      await router.navigateByUrl('/video/v1');

      const checked = auth.verifySession();
      apollo.expectOne(MeDocument).flush({ data: { me: null } });
      await checked;

      expect(location()).toEqual({ path: '/login', returnUrl: '/video/v1' });
      expect(auth.currentUser()).toBeNull();
    });

    it('stays put when the session is still there', async () => {
      /*
        Given "alice" is logged in on "/video/v1"
        When the session is checked and the backend still says "alice"
        Then the app is still on "/video/v1"
        And the current user is still "alice"
      */
      await loadAs(alice);
      await router.navigateByUrl('/video/v1');

      const checked = auth.verifySession();
      apollo.expectOne(MeDocument).flush({ data: { me: alice } });
      await checked;

      expect(location().path).toBe('/video/v1');
      expect(auth.currentUser()?.username).toBe('alice');
    });
  });
});
