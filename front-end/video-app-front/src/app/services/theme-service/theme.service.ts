import { effect, inject, Injectable, signal } from '@angular/core';
import { PageStateService } from '../Page-state-service/page-state.service';

@Injectable({ providedIn: 'root' })
export class ThemeService {
  private readonly STORAGE_KEY = 'app-theme';
  private stateService = inject(PageStateService);

  isDark = signal<boolean>(this.loadTheme());

  constructor() {
    effect(() => {
      this.applyTheme(this.isDark());
    });
  }

  toggle(): void {
    this.isDark.update((v) => !v);
  }

  private loadTheme(): boolean {
    const stored = this.stateService.getPreference<string>(this.STORAGE_KEY);
    if (stored !== undefined) {
      return stored === 'dark';
    }
    return window.matchMedia('(prefers-color-scheme: dark)').matches;
  }

  private applyTheme(dark: boolean): void {
    document.documentElement.classList.toggle('dark', dark);
    document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
    this.stateService.setPreference(this.STORAGE_KEY, dark ? 'dark' : 'light');
  }
}
