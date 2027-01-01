import { ChangeDetectionStrategy, Component, inject, input } from '@angular/core';
import { Router } from '@angular/router';
import { BarMenu } from '../bar-menu/bar-menu';
import { MODES, PAGES, SearchMode } from '../search.model';


@Component({
  selector: 'app-search-mode-select',
  imports: [BarMenu],
  changeDetection: ChangeDetectionStrategy.Eager,
  host: { class: 'shrink-0 pl-2 pr-3 border-r border-gray-300 dark:border-gray-600' },
  template: `<app-bar-menu label="Search for" [options]="modes" [current]="mode()" (picked)="open($event)" />`,
})
export class SearchModeSelect {
  private router = inject(Router);

  mode = input.required<SearchMode>();
  readonly modes = MODES;

  open(mode: SearchMode) {
    void this.router.navigateByUrl(PAGES[mode]);
  }
}
