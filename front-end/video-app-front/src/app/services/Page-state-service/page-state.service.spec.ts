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
    it('hands a state back once', () => {
      /*
        Given the state { page: 3, tags: ["4k"] } was saved under "browser"
        When it is taken
        Then the same state comes back
        When it is taken again
        Then nothing comes back
      */
      state.setState('browser', { page: 3, tags: ['4k'] });

      expect(state.takeState('browser')).toEqual({ page: 3, tags: ['4k'] });
      expect(state.takeState('browser')).toBeUndefined();
    });

    it('round-trips values that look empty', () => {
      /*
        Given 0, "", false and [] were saved for this tab under four keys
        When each is taken
        Then each comes back as saved, not as nothing
      */
      const saved: [string, unknown][] = [['zero', 0], ['blank', ''], ['no', false], ['none', []]];
      for (const [key, value] of saved) state.setState(key, value);

      expect(saved.map(([key]) => state.takeState(key))).toEqual([0, '', false, []]);
    });

    it('clears every state but no preference', () => {
      /*
        Given states under "browser" and "home", and the preference "theme" set to "dark"
        When all tab states are cleared
        Then neither state comes back
        And the "theme" preference still does
      */
      state.setState('browser', 'a');
      state.setState('home', 'b');
      state.setPreference('theme', 'dark');

      state.clearAllTabStates();

      expect([state.takeState('browser'), state.takeState('home')]).toEqual([undefined, undefined]);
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
