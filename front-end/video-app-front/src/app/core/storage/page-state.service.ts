import { Injectable } from "@angular/core";

/*
  The only place in the app that touches Web Storage (pinned by storage-access.guard.spec.ts),
  so a value's format, its error handling and what logout clears are decided once.

  Two kinds of value go through it:
  - states: what a page left for its next visit in this tab, kept in sessionStorage and
    read once (takeState removes them);
  - preferences: kept in localStorage until changed, and never cleared wholesale.
*/
@Injectable({providedIn: 'root'})
export class PageStateService {

    setState<T>(key: string, value: T): void {
        sessionStorage.setItem(key, JSON.stringify(value));
    }

    takeState<T>(key: string): T | undefined {
        const item = sessionStorage.getItem(key);
        if (item === null) return undefined;
        sessionStorage.removeItem(key);
        return JSON.parse(item) as T;
    }

    clearAllTabStates(): void {
        sessionStorage.clear();
    }

    /*
      A preference only makes the app remember a choice, so a browser that blocks storage,
      or a value that no longer parses, reads as "never set" instead of breaking the page.
    */
    getPreference<T>(key: string): T | undefined {
        let item: string | null;
        try {
            item = localStorage.getItem(key);
        } catch {
            return undefined;
        }
        if (item === null) return undefined;
        try {
            return JSON.parse(item) as T;
        } catch {
            // Written as plain text before preferences were JSON-encoded ("grid", "dark").
            return item as T;
        }
    }

    setPreference<T>(key: string, value: T): void {
        try {
            localStorage.setItem(key, JSON.stringify(value));
        } catch {
            // Not remembered across reloads; the choice itself still applies.
        }
    }
}
