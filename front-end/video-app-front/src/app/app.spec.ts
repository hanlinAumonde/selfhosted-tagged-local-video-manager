import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { ApolloTestingModule } from 'apollo-angular/testing';
import { App } from './app';
import { AuthUser } from './core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../testing/apollo-testing';
import { anAdmin, logInAs } from '../testing/auth-testing';

@Component({ template: '' })
class Blank {}

@Component({ template: 'home page' })
class CountedPage {
  static created = 0;
  constructor() {
    CountedPage.created++;
  }
}

const tick = () => new Promise<void>(resolve => setTimeout(resolve));

describe('App', () => {
  let fixture: ComponentFixture<App>;
  /** Holds the first navigation at its guard until the test lets it through. */
  let letThrough: (allowed: boolean) => void;

  function configure() {
    const held = new Promise<boolean>(resolve => (letThrough = resolve));
    TestBed.configureTestingModule({
      imports: [App, ApolloTestingModule],
      providers: [
        provideRouter([
          // The flag the real login route carries (app.routes.ts).
          { path: 'login', component: Blank, data: { bare: true } },
          { path: 'held', component: Blank, data: { bare: true }, canActivate: [() => held] },
          { path: 'home', component: CountedPage },
          { path: '**', component: Blank },
        ]),
      ],
    });
  }

  async function showApp(user: AuthUser | null, url: string) {
    configure();
    apolloAsInTheApp();
    await logInAs(user);
    fixture = TestBed.createComponent(App);
    await TestBed.inject(Router).navigateByUrl(url);
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  it('shows the login page without the sidebar and the header', async () => {
    /*
      Given nobody is logged in
      When the app is on "/login"
      Then neither the sidebar nor the header is shown
    */
    const app = await showApp(null, '/login');

    expect(app.querySelector('app-sidebar')).toBeNull();
    expect(app.querySelector('app-header')).toBeNull();
  });

  it('shows the sidebar and the header on every other page', async () => {
    /*
      Given "alice" is logged in
      When the app is on "/home"
      Then the sidebar and the header are shown
    */
    const app = await showApp(anAdmin(), '/home');

    expect(app.querySelector('app-sidebar')).not.toBeNull();
    expect(app.querySelector('app-header')).not.toBeNull();
  });

  it('draws neither the sidebar nor the header before it knows which page it is on', async () => {
    /*
      Given the app has started and its first navigation, to a page drawn on its own, is still deciding
      Then neither the sidebar nor the header is shown
      When the navigation completes
      Then they are still not shown
    */
    configure();
    apolloAsInTheApp();
    await logInAs(null);
    fixture = TestBed.createComponent(App);
    const app = fixture.nativeElement as HTMLElement;
    const navigation = TestBed.inject(Router).navigateByUrl('/held');
    await tick();
    fixture.detectChanges();

    expect(app.querySelector('app-sidebar')).toBeNull();
    expect(app.querySelector('app-header')).toBeNull();

    letThrough(true);
    await navigation;
    await fixture.whenStable();
    expect(app.querySelector('app-sidebar')).toBeNull();
    expect(app.querySelector('app-header')).toBeNull();
  });

  it('creates the page once when leaving the login page for one with the sidebar', async () => {
    /*
      Given the app is on "/login"
      When it goes to "/home"
      Then the home page was created exactly once, with the sidebar and the header around it
    */
    const app = await showApp(anAdmin(), '/login');
    CountedPage.created = 0;

    await TestBed.inject(Router).navigateByUrl('/home');
    await fixture.whenStable();

    expect(CountedPage.created).toBe(1);
    expect(app.textContent).toContain('home page');
    expect(app.querySelector('app-sidebar')).not.toBeNull();
    expect(app.querySelector('app-header')).not.toBeNull();
  });
});
