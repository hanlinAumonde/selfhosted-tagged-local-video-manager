import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { Sidebar } from './sidebar';
import { PageStateService } from '../../../services/Page-state-service/page-state.service';
import { environment } from '../../../../environments/environment';
import { ApolloTestingModule } from 'apollo-angular/testing';
import { AuthUser } from '../../../core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { anAdmin, aUser, logInAs } from '../../../../testing/auth-testing';

describe('Sidebar', () => {
  let fixture: ComponentFixture<Sidebar>;

  async function showSidebar(user: AuthUser) {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [provideRouter([{ path: '**', children: [] }])],
    });
    apolloAsInTheApp();
    await logInAs(user);
    fixture = TestBed.createComponent(Sidebar);
    await fixture.whenStable();
  }

  beforeEach(async () => {
    // Most of these are about what an admin sees; an ordinary user's sidebar has its own case.
    await showSidebar(anAdmin());
  });

  afterEach(() => {
    sessionStorage.clear();
    localStorage.clear();
  });

  const links = () => [...(fixture.nativeElement as HTMLElement).querySelectorAll<HTMLAnchorElement>('nav a')];

  it('links to every page', async () => {
    /*
      Given the sidebar is shown
      Then it links to "/home", "/search", "/file-browser" and "/management"
    */
    expect(links().map(a => a.getAttribute('href'))).toEqual(['/home', '/search', '/file-browser', '/management']);
  });

  it('forgets the state this tab kept for the pages when the user navigates', async () => {
    /*
      Given this tab kept the search page state and another tab shared a state
      When the user clicks "Search" in the sidebar
      Then the state this tab kept is gone
      And the shared state is still there
    */
    const states = TestBed.inject(PageStateService);
    states.setState('search', { title: 'cat' }, 'tab');
    states.setState('shared', { title: 'dog' }, 'crossTab');

    links()[1].click();
    await fixture.whenStable();

    expect(states.takeState('search', 'tab')).toBeUndefined();
    expect(states.takeState('shared', 'crossTab')).toEqual({ title: 'dog' });
  });

  it('scrolls the page back to the top', async () => {
    /*
      Given the main container is scrolled down
      When the user clicks the scroll-to-top button
      Then the main container scrolls smoothly to the top
    */
    const main = document.createElement('div');
    main.id = environment.containerIds.rootMainContainerId;
    main.scrollTo = vi.fn();
    document.body.appendChild(main);

    (fixture.nativeElement as HTMLElement).querySelector<HTMLButtonElement>('aside > div:last-child button')!.click();

    expect(main.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: 'smooth' });
    main.remove();
  });

  it('shows an ordinary user only the pages anyone may open', async () => {
    /*
      Given "bob" (user) is logged in
      Then the sidebar links to "/home" and "/search" only
    */
    TestBed.resetTestingModule();
    await showSidebar(aUser());

    expect(links().map(a => a.getAttribute('href'))).toEqual(['/home', '/search']);
  });

  const profileLink = () => (fixture.nativeElement as HTMLElement).querySelector<HTMLAnchorElement>('a[aria-label="My page"]');

  it.each([['an admin', anAdmin()], ['an ordinary user', aUser()]])('links %s to their own page', async (_, user) => {
    /*
      Given the user is logged in, whatever their role
      Then the sidebar links to "/me", apart from the page links
    */
    TestBed.resetTestingModule();
    await showSidebar(user);

    expect(profileLink()!.getAttribute('href')).toBe('/me');
    expect(links()).not.toContain(profileLink());
  });

  it('forgets the state this tab kept when the user opens their own page', async () => {
    /*
      Given this tab kept the search page state
      When the user clicks the link to their own page
      Then the state this tab kept is gone
    */
    const states = TestBed.inject(PageStateService);
    states.setState('search', { title: 'cat' }, 'tab');

    profileLink()!.click();
    await fixture.whenStable();

    expect(states.takeState('search', 'tab')).toBeUndefined();
  });
});
