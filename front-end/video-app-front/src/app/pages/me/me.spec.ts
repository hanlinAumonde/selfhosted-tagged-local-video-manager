import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatButtonHarness } from '@angular/material/button/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { Me } from './me';
import { AuthService } from '../../services/auth-service/auth.service';
import { GRAPHQL_WS_CLIENT } from '../../core/graphql/ws-client';
import { LogoutDocument } from '../../core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../../../testing/apollo-testing';
import { aUser, logInAs } from '../../../testing/auth-testing';

const tick = () => new Promise<void>(resolve => setTimeout(resolve));

@Component({ template: 'profile content' })
class ProfileStandIn {}

@Component({ template: '' })
class Blank {}

describe('Me', () => {
  let harness: RouterTestingHarness;
  let apollo: ApolloTestingController;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [
        provideRouter([
          { path: 'me', component: Me, children: [{ path: 'profile', component: ProfileStandIn }] },
          { path: '**', component: Blank },
        ]),
        { provide: GRAPHQL_WS_CLIENT, useValue: { terminate: vi.fn() } },
      ],
    });
    apollo = apolloAsInTheApp();
    await logInAs(aUser('bob'));
    harness = await RouterTestingHarness.create('/me/profile');
    await settle();
  });

  async function settle() {
    await tick();
    harness.detectChanges();
    await harness.fixture.whenStable();
  }

  const element = () => harness.fixture.nativeElement as HTMLElement;
  const navLinks = () => [...element().querySelectorAll<HTMLAnchorElement>('nav a')];

  it('lays out its four pages beside the one open', () => {
    /*
      Given the profile page is open
      Then the navigation links to Profile, History, Loved and Settings, in that order
      And the profile page is shown beside it, its link marked current
    */
    expect(navLinks().map(a => [a.textContent!.trim(), a.getAttribute('href')])).toEqual([
      ['Profile', '/me/profile'],
      ['History', '/me/history'],
      ['Loved', '/me/loved'],
      ['Settings', '/me/settings'],
    ]);
    expect(element().textContent).toContain('profile content');
    expect(navLinks()[0].getAttribute('aria-current')).toBe('page');
  });

  it('logs the user out from the bottom of the navigation', async () => {
    /*
      Given "bob" is logged in on his page
      When he clicks "Log out"
      Then the logout mutation is sent
      And the app is on the login page with nobody logged in
    */
    await (await TestbedHarnessEnvironment.loader(harness.fixture).getHarness(MatButtonHarness.with({ text: /Log out/ }))).click();
    await tick();
    apollo.expectOne(LogoutDocument).flushData({ logout: true });
    await settle();

    expect(TestBed.inject(Router).url).toBe('/login');
    expect(TestBed.inject(AuthService).currentUser()).toBeNull();
  });
});
