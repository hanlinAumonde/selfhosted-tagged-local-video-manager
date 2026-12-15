import { Component, computed, inject, signal, ChangeDetectionStrategy } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { apply, form, FormField, FormRoot, submit } from '@angular/forms/signals';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatButtonModule } from '@angular/material/button';
import {
  MAT_DIALOG_DATA,
  MatDialogActions,
  MatDialogClose,
  MatDialogContent,
  MatDialogRef,
  MatDialogTitle
} from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';
import { SearchField } from '@core/graphql/generated/graphql';
import { initialResultState } from '@core/graphql/result-state';
import { maxLengthRule } from '@shared/forms/form.rules';
import { tagListRule } from '@shared/tags/tag.rules';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { TagChipInput } from '@shared/tags/tag-chip-input/tag-chip-input';

export interface SearchPanelData {
  /** The directory the search runs in, in DB path format. */
  directoryPath: string;
}

/**
 * What the search panel asks for. Blank fields are not filters — the panel always sends
 * all three, and the backend ignores the ones that would narrow nothing.
 */
export interface DirectorySearchCriteria {
  name: string;
  author: string;
  tags: string[];
}

@Component({
  selector: 'app-search-panel',
  imports: [
    FormField,
    FormRoot,
    MatAutocompleteModule,
    MatButtonModule,
    MatDialogActions,
    MatDialogClose,
    MatDialogContent,
    MatDialogTitle,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    TagChipInput
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './search-panel.html'
})
export class SearchPanel {
  readonly dialogRef = inject(MatDialogRef<SearchPanel, DirectorySearchCriteria>);
  readonly data = inject<SearchPanelData>(MAT_DIALOG_DATA);
  private catalogApi = inject(CatalogApiService);

  protected searchModel = signal({
    name: '',
    author: '',
    tags: [] as string[]
  });

  searchForm = form(
    this.searchModel,
    path => {
      maxLengthRule(path.name, VALIDATION_LIMITS.NAME_MAX_LENGTH);
      maxLengthRule(path.author, VALIDATION_LIMITS.AUTHOR_MAX_LENGTH);
      apply(path.tags, tagListRule);
    },
    { submission: { action: () => this.closeWithCriteria() } },
  );

  nameSuggestions = toSignal(
    this.catalogApi.getSuggestionsQuery(
      toObservable(computed(() => this.searchModel().name)),
      SearchField.Name
    ),
    { initialValue: initialResultState<string[]>([]) }
  );

  authorSuggestions = toSignal(
    this.catalogApi.getSuggestionsQuery(
      toObservable(computed(() => this.searchModel().author)),
      SearchField.Author
    ),
    { initialValue: initialResultState<string[]>([]) }
  );

  /**
   * A search with every field blank is the listing the browser already shows, and the
   * backend refuses it rather than walking the whole tree for nothing.
   */
  canSearch = computed(() => {
    const draft = this.searchModel();
    return !!(draft.name.trim() || draft.author.trim() || draft.tags.length > 0);
  });

  search() {
    if (!this.canSearch()) return;
    submit(this.searchForm);
  }

  private async closeWithCriteria(): Promise<null> {
    const draft = this.searchModel();
    this.dialogRef.close({
      name: draft.name.trim(),
      author: draft.author.trim(),
      tags: draft.tags
    });
    return null;
  }
}
