import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';

/** Picks one of a few options inside a search bar, without a frame of its own. */
@Component({
  selector: 'app-bar-menu',
  imports: [MatIconModule, MatMenuModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  // Inline, as elements are by default, it would take the clicks meant for the button in it.
  host: { class: 'block' },
  template: `
    <button
      type="button"
      [attr.aria-label]="label() + ': ' + shown()"
      [matMenuTriggerFor]="menu"
      class="h-10 flex items-center font-medium whitespace-nowrap dark:text-gray-100 cursor-pointer"
    >
      {{ shown() }}
      <mat-icon fontIcon="arrow_drop_down"></mat-icon>
    </button>
    <mat-menu #menu>
      @for (option of options(); track option.value) {
        <button
          mat-menu-item
          role="menuitemradio"
          [attr.aria-checked]="option.value === current()"
          [class.bg-gray-200]="option.value === current()"
          [class.dark:bg-neutral-700]="option.value === current()"
          (click)="pick(option.value)"
        >
          {{ option.label }}
        </button>
      }
    </mat-menu>
  `,
})
export class BarMenu<T extends string> {
  /** What is being picked, for those who cannot see where the menu stands. */
  label = input.required<string>();
  options = input.required<readonly { value: T; label: string }[]>();
  current = input.required<T>();
  picked = output<T>();

  shown = computed(() => this.options().find(option => option.value === this.current())?.label ?? '');

  protected pick(value: T) {
    if (value !== this.current()) this.picked.emit(value);
  }
}
