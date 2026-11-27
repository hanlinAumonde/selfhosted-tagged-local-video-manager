import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatButtonHarness } from '@angular/material/button/testing';

import { Header } from './header';
import { ThemeService } from '../../../services/theme-service/theme.service';
import { provideRouter, Router } from '@angular/router';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';
import { LogoutDocument } from '../../../core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { anAdmin, logInAs } from '../../../../testing/auth-testing';

describe('Header', () => {
  let fixture: ComponentFixture<Header>;
  let apollo: ApolloTestingController;

  beforeEach(async () => {
    localStorage.setItem('app-theme', 'light');
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [provideRouter([{ path: '**', children: [] }])],
    });
    apollo = apolloAsInTheApp();
    await logInAs(anAdmin('alice'));
    fixture = TestBed.createComponent(Header);
    await fixture.whenStable();
  });

  afterEach(() => localStorage.clear());

  const text = () => (fixture.nativeElement as HTMLElement).textContent!.replace(/\s+/g, ' ');

  it('shows the page title', async () => {
    /*
      Given the title is "File Browser"
      Then the header shows "File Browser"
    */
    fixture.componentRef.setInput('title', 'File Browser');
    await fixture.whenStable();

    expect((fixture.nativeElement as HTMLElement).querySelector('h1')!.textContent).toBe('File Browser');
  });

  it('switches between the light and the dark theme', async () => {
    /*
      Given the light theme is on
      Then the toggle offers the dark mode
      When the user clicks the toggle
      Then the dark theme is on and the toggle offers the light mode
    */
    expect(text()).toContain('dark_mode');

    await (await TestbedHarnessEnvironment.loader(fixture).getHarness(MatButtonHarness.with({ selector: '[mattooltip="Toggle theme"]' }))).click();

    expect(TestBed.inject(ThemeService).isDark()).toBe(true);
    expect(text()).toContain('light_mode');
  });

  it('shows who is logged in', async () => {
    /*
      Given "alice" is logged in
      Then the header shows "alice"
    */
    expect(text()).toContain('alice');
  });

  it('logs the user out', async () => {
    /*
      Given "alice" is logged in
      When she clicks "Log out"
      Then the auth service logs her out
    */
    await (await TestbedHarnessEnvironment.loader(fixture).getHarness(MatButtonHarness.with({ selector: '[aria-label="Log out"]' }))).click();
    await new Promise<void>(resolve => setTimeout(resolve));
    apollo.expectOne(LogoutDocument).flushData({ logout: true });
    await new Promise<void>(resolve => setTimeout(resolve));
    await fixture.whenStable();

    expect(TestBed.inject(Router).url).toBe('/login');
    expect(text()).not.toContain('alice');
  });
});
