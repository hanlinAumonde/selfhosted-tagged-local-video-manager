import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatButtonHarness } from '@angular/material/button/testing';
import { ApolloTestingController, ApolloTestingModule, TestOperation } from 'apollo-angular/testing';

import { Login } from './login';
import { GRAPHQL_WS_CLIENT } from '@core/graphql/ws-client';
import { LoginDocument, MeDocument, Role } from '@core/graphql/generated/graphql';
import { AUTH_CHANNEL } from '@core/constants/auth';
import { apolloAsInTheApp } from '@testing/apollo-testing';

/** Apollo hands results to subscribers asynchronously. */
const tick = () => new Promise<void>(resolve => setTimeout(resolve));

@Component({ template: '' })
class Blank {}

const alice = { __typename: 'AuthUser', id: 'u1', username: 'alice', role: Role.Admin };

describe('Login', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;
  let router: Router;
  let openSlowPage: () => void;

  async function openLogin(url = '/login') {
    const slowPageReady = new Promise<boolean>(resolve => (openSlowPage = () => resolve(true)));
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: 'login', component: Login },
          { path: 'slow', component: Blank, canActivate: [() => slowPageReady] },
          { path: '**', component: Blank },
        ]),
        { provide: GRAPHQL_WS_CLIENT, useValue: { terminate: vi.fn() } },
      ],
    });
    apollo = apolloAsInTheApp();
    router = TestBed.inject(Router);
    harness = await RouterTestingHarness.create(url);
    await settle();
  }

  async function settle() {
    await tick();
    harness.detectChanges();
    await harness.fixture.whenStable();
  }

  const element = () => harness.routeNativeElement as HTMLElement;
  const input = (name: string) => element().querySelector<HTMLInputElement>(`#login-${name}`)!;
  const loginButton = () =>
    TestbedHarnessEnvironment.loader(harness.fixture).getHarness(MatButtonHarness.with({ text: 'Log in' }));

  async function type(name: string, value: string) {
    input(name).value = value;
    input(name).dispatchEvent(new Event('input'));
    await settle();
  }

  async function fillIn(username = 'alice', password = 'secret', rememberMe = false) {
    await type('username', username);
    await type('password', password);
    if (rememberMe) {
      input('rememberMe').click();
      await settle();
    }
  }

  async function submit(): Promise<TestOperation> {
    await (await loginButton()).click();
    await settle();
    return apollo.expectOne(LoginDocument);
  }

  async function succeed(op: TestOperation) {
    op.flush({ data: { login: alice } });
    await settle();
  }

  const url = () => decodeURIComponent(router.url);

  it('logs in and goes to the page the user came for', async () => {
    /*
      Given the login page was opened with returnUrl "/search?title=cat"
      When the user enters "alice" and her password, checks remember-me and submits
      Then the login mutation is sent with "alice", the password and rememberMe true
      And when it succeeds the app is on "/search?title=cat"
    */
    await openLogin('/login?returnUrl=' + encodeURIComponent('/search?title=cat'));
    await fillIn('alice', 'secret', true);

    const op = await submit();
    expect(op.operation.variables).toEqual({ username: 'alice', password: 'secret', rememberMe: true });
    await succeed(op);

    expect(url()).toBe('/search?title=cat');
  });

  it('goes to the home page when there was no page to return to', async () => {
    /*
      Given the login page was opened without a returnUrl
      When the user logs in successfully without remember-me
      Then the login mutation is sent with rememberMe false
      And the app is on "/home"
    */
    await openLogin();
    await fillIn();

    const op = await submit();
    expect(op.operation.variables['rememberMe']).toBe(false);
    await succeed(op);

    expect(url()).toBe('/home');
  });

  it('does not follow a returnUrl that leads off the app', async () => {
    /*
      Given the login page was opened with returnUrl "//evil.example/x"
      When the user logs in successfully
      Then the app is on "/home"
    */
    await openLogin('/login?returnUrl=' + encodeURIComponent('//evil.example/x'));
    await fillIn();

    await succeed(await submit());

    expect(url()).toBe('/home');
  });

  it('says why the login was refused and stays on the page', async () => {
    /*
      Given the backend refuses the login with "Invalid username or password"
      When the user submits
      Then the page shows "Invalid username or password"
      And the app is still on the login page
    */
    await openLogin();
    await fillIn('alice', 'wrong');

    (await submit()).flush({ data: null, errors: [{ message: 'Invalid username or password' }] });
    await settle();

    expect(element().textContent).toContain('Invalid username or password');
    expect(url()).toBe('/login');
  });

  it('stays disabled after the login succeeds until the page is left', async () => {
    /*
      Given the page the user came for is slow to open
      When the user logs in and the backend accepts it
      Then the login page is still shown and its button is disabled
      When the page the user came for opens
      Then the app is on that page
    */
    await openLogin('/login?returnUrl=/slow');
    await fillIn();

    (await submit()).flush({ data: { login: alice } });
    // Not settle() or a harness: both wait for the navigation held back here.
    await tick();
    harness.detectChanges();
    await tick();
    harness.detectChanges();
    expect(url()).toBe('/login?returnUrl=/slow');
    expect(element().querySelector<HTMLButtonElement>('button')!.disabled).toBe(true);

    openSlowPage();
    await settle();
    expect(url()).toBe('/slow');
  });

  it('can be submitted again after the login was refused', async () => {
    /*
      Given the user submitted a wrong password
      When the backend refuses the login
      Then the login button is enabled again
    */
    await openLogin();
    await fillIn('alice', 'wrong');

    const op = await submit();
    expect(await (await loginButton()).isDisabled()).toBe(true);
    op.flush({ data: null, errors: [{ message: 'Invalid username or password' }] });
    await settle();

    expect(await (await loginButton()).isDisabled()).toBe(false);
  });

  it('cannot be submitted until both fields are filled', async () => {
    /*
      Given the login page is open
      Then the login button is disabled
      When only the username is filled
      Then it is still disabled
      When the password is filled too
      Then it is enabled
    */
    await openLogin();
    expect(await (await loginButton()).isDisabled()).toBe(true);

    await type('username', 'alice');
    expect(await (await loginButton()).isDisabled()).toBe(true);

    await type('password', 'secret');
    expect(await (await loginButton()).isDisabled()).toBe(false);
  });

  it('submits with Enter', async () => {
    /*
      Given both fields are filled
      When the user presses Enter in the form
      Then the login mutation is sent
    */
    await openLogin();
    await fillIn();

    // What Enter in a field of a form does in a browser.
    element().querySelector('form')!.requestSubmit();
    await settle();

    apollo.expectOne(LoginDocument);
  });

  it('sends the login only once while it is in flight', async () => {
    /*
      Given both fields are filled
      When the user submits twice before the backend answers
      Then exactly one login mutation is sent
    */
    await openLogin();
    await fillIn();

    element().querySelector('form')!.requestSubmit();
    element().querySelector('form')!.requestSubmit();
    await settle();

    expect(apollo.match(LoginDocument)).toHaveLength(1);
  });

  it('goes on to the page the user came for when they log in in another tab', async () => {
    /*
      Given the login page was opened with returnUrl "/search?title=cat"
      When "alice" logs in in another tab
      Then this tab learns she is logged in
      And it is on "/search?title=cat" without anything typed here
    */
    await openLogin('/login?returnUrl=' + encodeURIComponent('/search?title=cat'));
    const otherTab = new BroadcastChannel(AUTH_CHANNEL);

    otherTab.postMessage({ type: 'login', userId: 'u1' });
    // The message arrives on a later turn of the event loop; this tab then asks who it is.
    let asked = apollo.match(MeDocument);
    for (let i = 0; i < 50 && asked.length === 0; i++) {
      await new Promise(resolve => setTimeout(resolve, 5));
      asked = apollo.match(MeDocument);
    }
    otherTab.close();
    expect(asked).toHaveLength(1);
    asked[0].flush({ data: { me: alice } });
    await settle();
    await settle();

    expect(url()).toBe('/search?title=cat');
  });
});
