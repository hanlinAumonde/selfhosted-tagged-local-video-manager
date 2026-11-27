import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { ApolloTestingModule } from 'apollo-angular/testing';
import { App } from './app';
import { AuthUser } from './core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../testing/apollo-testing';
import { anAdmin, logInAs } from '../testing/auth-testing';

@Component({ template: '' })
class Blank {}

describe('App', () => {
  async function showApp(user: AuthUser | null, url: string) {
    TestBed.configureTestingModule({
      imports: [App, ApolloTestingModule],
      providers: [
        provideRouter([
          // The flag the real login route carries (app.routes.ts).
          { path: 'login', component: Blank, data: { bare: true } },
          { path: '**', component: Blank },
        ]),
      ],
    });
    apolloAsInTheApp();
    await logInAs(user);
    const fixture = TestBed.createComponent(App);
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
});
