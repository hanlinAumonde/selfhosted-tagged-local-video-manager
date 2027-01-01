import { ChangeDetectionStrategy, Component, inject, input, model, output } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { FormValueControl, ValidationError } from '@angular/forms/signals';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { debounceTime, distinctUntilChanged, switchMap } from 'rxjs/operators';
import { initialResultState } from '@core/graphql/result-state';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { SERIES_NAME_SUGGESTION_LIMIT } from '@core/constants/suggestion-limit';


@Component({
  selector: 'app-series-name-input',
  imports: [
    MatAutocompleteModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './series-name-input.html',
})
export class SeriesNameInput implements FormValueControl<string> {
  private catalogApi = inject(CatalogApiService);

  value = model('');
  errors = input<readonly ValidationError.WithOptionalFieldTree[]>([]);
  disabled = input(false);
  touch = output<void>();

  suggestionPicked = output<string>();

  protected suggestions = toSignal(
    toObservable(this.value).pipe(
      debounceTime(300),
      distinctUntilChanged(),
      switchMap(prefix => this.catalogApi.searchSeriesByPrefixQuery(prefix ?? '', SERIES_NAME_SUGGESTION_LIMIT)),
    ),
    { initialValue: initialResultState<string[]>([]) },
  );

  protected onInput(event: Event) {
    this.value.set((event.target as HTMLInputElement).value);
  }

  protected pick(name: string) {
    this.value.set(name);
    this.suggestionPicked.emit(name);
  }
}
