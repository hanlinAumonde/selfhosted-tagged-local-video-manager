import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatButtonHarness } from '@angular/material/button/testing';

import { Header } from './header';
import { ThemeService } from '../../../services/theme-service/theme.service';
import { provideRouter } from '@angular/router';
import { ApolloTestingModule } from 'apollo-angular/testing';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { anAdmin, logInAs } from '../../../../testing/auth-testing';

describe('Header', () => {
  let fixture: ComponentFixture<Header>;

  beforeEach(async () => {
    localStorage.setItem('app-theme', 'light');
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [provideRouter([{ path: '**', children: [] }])],
    });
    apolloAsInTheApp();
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

  it('leaves logging out to the profile page', async () => {
    /*
      Given "alice" is logged in
      Then the header has no "Log out" button
    */
    expect((fixture.nativeElement as HTMLElement).querySelector('[aria-label="Log out"]')).toBeNull();
  });
});
