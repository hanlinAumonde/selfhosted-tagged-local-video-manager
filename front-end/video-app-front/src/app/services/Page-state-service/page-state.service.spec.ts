import { TestBed } from '@angular/core/testing';

import { PageStateService } from './page-state.service';

describe('PageStateService', () => {
  let state: PageStateService;

  beforeEach(() => {
    TestBed.configureTestingModule({});
    state = TestBed.inject(PageStateService);
  });

  afterEach(() => {
    localStorage.clear();
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  describe('handed-over states (read once)', () => {
    it('hands a tab-only state back once', () => {
      /*
        Given a search state { page: 3, tags: ["4k"] } was saved for this tab under "search"
        When it is taken as a cross-tab state
        Then nothing comes back
        When it is taken for this tab
        Then the same state comes back
        When it is taken for this tab again
        Then nothing comes back
      */
      state.setState('search', { page: 3, tags: ['4k'] }, 'tab');

      expect(state.takeState('search', 'crossTab')).toBeUndefined();
      expect(state.takeState('search', 'tab')).toEqual({ page: 3, tags: ['4k'] });
      expect(state.takeState('search', 'tab')).toBeUndefined();
    });

    it('hands a cross-tab state back once', () => {
      /*
        Given a search state { tags: ["4k"] } was saved for other tabs under "search"
        When it is taken as a cross-tab state
        Then the same state comes back
        When it is taken again
        Then nothing comes back
      */
      state.setState('search', { tags: ['4k'] }, 'crossTab');

      expect(state.takeState('search', 'crossTab')).toEqual({ tags: ['4k'] });
      expect(state.takeState('search', 'crossTab')).toBeUndefined();
    });

    it('keeps tab-only and cross-tab states under the same key apart', () => {
      /*
        Given state "tab" was saved for this tab and state "shared" for other tabs, both under "search"
        When each is taken
        Then the tab-only take returns "tab" and the cross-tab take returns "shared"
      */
      state.setState('search', 'tab', 'tab');
      state.setState('search', 'shared', 'crossTab');

      expect(state.takeState('search', 'tab')).toBe('tab');
      expect(state.takeState('search', 'crossTab')).toBe('shared');
    });

    it('round-trips values that look empty', () => {
      /*
        Given 0, "", false and [] were saved for this tab under four keys
        When each is taken
        Then each comes back as saved, not as nothing
      */
      const saved: [string, unknown][] = [['zero', 0], ['blank', ''], ['no', false], ['none', []]];
      for (const [key, value] of saved) state.setState(key, value, 'tab');

      expect(saved.map(([key]) => state.takeState(key, 'tab'))).toEqual([0, '', false, []]);
    });

    it('clears one key in one scope only', () => {
      /*
        Given state "a" for this tab under "search", state "b" for other tabs under "search",
          and state "c" for this tab under "home"
        When the tab-only "search" state is cleared
        Then taking it returns nothing
        And the cross-tab "search" state and the tab-only "home" state are still there
      */
      state.setState('search', 'a', 'tab');
      state.setState('search', 'b', 'crossTab');
      state.setState('home', 'c', 'tab');

      state.clearState('search', 'tab');

      expect(state.takeState('search', 'tab')).toBeUndefined();
      expect(state.takeState('search', 'crossTab')).toBe('b');
      expect(state.takeState('home', 'tab')).toBe('c');
    });

    it('clears every tab-only state but no cross-tab state or preference', () => {
      /*
        Given tab-only states under "search" and "home", a cross-tab state under "search",
          and the preference "theme" set to "dark"
        When all tab states are cleared
        Then neither tab-only state comes back
        And the cross-tab state and the "theme" preference still do
      */
      state.setState('search', 'a', 'tab');
      state.setState('home', 'b', 'tab');
      state.setState('search', 'shared', 'crossTab');
      state.setPreference('theme', 'dark');

      state.clearAllTabStates();

      expect([state.takeState('search', 'tab'), state.takeState('home', 'tab')]).toEqual([undefined, undefined]);
      expect(state.takeState('search', 'crossTab')).toBe('shared');
      expect(state.getPreference('theme')).toBe('dark');
    });
  });

  describe('preferences (kept)', () => {
    it('keeps a preference across reads', () => {
      /*
        Given the preference "pick-tags" was set to ["cats", "4k"]
        When it is read twice
        Then both reads return ["cats", "4k"]
      */
      state.setPreference('pick-tags', ['cats', '4k']);

      expect(state.getPreference('pick-tags')).toEqual(['cats', '4k']);
      expect(state.getPreference('pick-tags')).toEqual(['cats', '4k']);
    });

    it('returns nothing for a preference never set', () => {
      /*
        Given no preference "view-mode" was set
        When it is read
        Then nothing comes back
      */
      expect(state.getPreference('view-mode')).toBeUndefined();
    });

    it('reads a preference stored as plain text before values were JSON-encoded', () => {
      /*
        Given localStorage holds the plain text grid under "view-mode", as older versions wrote it
        When the preference "view-mode" is read
        Then "grid" comes back
      */
      localStorage.setItem('view-mode', 'grid');

      expect(state.getPreference('view-mode')).toBe('grid');
    });

    it('returns nothing when the browser refuses to read storage', () => {
      /*
        Given reading localStorage throws, as in a browser that blocks site data
        When the preference "view-mode" is read
        Then nothing comes back and no error escapes
      */
      vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => { throw new DOMException('blocked', 'SecurityError'); });

      expect(state.getPreference('view-mode')).toBeUndefined();
    });

    it('lets a refused write go without an error', () => {
      /*
        Given writing localStorage throws, as when storage is full or blocked
        When the preference "view-mode" is set to "grid"
        Then no error escapes
      */
      vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('full', 'QuotaExceededError'); });

      expect(() => state.setPreference('view-mode', 'grid')).not.toThrow();
    });
  });
});
