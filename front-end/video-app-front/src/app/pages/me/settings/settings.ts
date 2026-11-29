import { ChangeDetectionStrategy, Component } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

@Component({
  selector: 'app-settings',
  imports: [MatIconModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  template: `
    <div class="flex items-center justify-center h-64 text-gray-400 dark:text-gray-500">
      <div class="text-center">
        <mat-icon fontIcon="settings" class="text-5xl! mb-2"></mat-icon>
        <p>Settings coming soon</p>
      </div>
    </div>
  `,
})
export class Settings {}
