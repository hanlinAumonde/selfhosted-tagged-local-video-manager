import { ChangeDetectionStrategy, Component, computed, inject, input, model, output, signal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { form, FormValueControl, ValidationError, FormField } from '@angular/forms/signals';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatChipsModule } from '@angular/material/chips';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { GqlService } from '../../../services/GQL-service/GQL.service';
import { TagSuggestion, VideoFilters } from '../../models/search.model';
import { ValidationService } from '../../../services/validation-service/validation.service';
import { maxLengthRule } from '../../../services/validation-service/validation.rules';
import { environment } from '../../../../environments/environment';

const WHOLE_LIBRARY: VideoFilters = { tags: [], author: '', title: '' };

/**
 * Edits a list of tags as removable chips with an autocompleting input.
 *
 * The text being typed is deliberately not part of the value: a parent form stores the
 * committed list and nothing else, which is what lets the tag rules live in its schema.
 */
@Component({
  selector: 'app-tag-chip-input',
  imports: [
    MatAutocompleteModule,
    MatChipsModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
    FormField
],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './tag-chip-input.html',
})
export class TagChipInput implements FormValueControl<string[]> {
  private gqlService = inject(GqlService);
  private validationService = inject(ValidationService);

  value = model<string[]>([]);

  errors = input<readonly ValidationError.WithOptionalFieldTree[]>([]);

  touch = output<void>();

  label = input('Tags');
  placeholder = input('');
  /** Extra classes for each chip, used to colour-code add versus remove lists. */
  chipClass = input('');
  emptyHint = input('No tags to suggest');

  /**
   * Tags the parent will not accept, with the reason. Adding one is refused and reported
   * through `rejected` rather than silently dropped.
   */
  disallowed = input<readonly string[]>([]);
  rejected = output<string>();

  /** Tells the user Enter adds a text no tag matches; only where adding it makes a new tag. */
  addHint = input(false);
  /** Chips and input on one line, without a frame, for a parent that draws its own. */
  inline = input(false);
  /** The videos whose most common tags are suggested while nothing is typed. */
  relatedTo = input(WHOLE_LIBRARY);
  /** A tag already in the list was entered again, so the list did not change. */
  repeated = output<void>();

  formModel = signal({ content: '' });
  tagInput = computed(() => this.formModel().content);

  form = form(this.formModel, path => {
    maxLengthRule(path.content, environment.VALIDATION_RULES.TAG_MAX_LENGTH)
  })

  protected suggestions = toSignal(
    this.gqlService.tagSuggestionsQuery(toObservable(this.tagInput), toObservable(this.relatedTo)),
    { initialValue: { ...this.gqlService.initialSignalData<TagSuggestion[]>([]), keyword: '' } },
  );
  
  protected readonly displayNothing = () => '';

  /*
    Enter waits until the suggestions answer the text as it is now. By then the user has seen
    whether a tag matches it, whatever its case, so adding the text as typed is their choice.
  */
  protected awaitingSuggestions = computed(() => this.suggestions().loading || this.suggestions().keyword !== this.tagInput());
  protected enterAdds = computed(() => this.addHint() && this.tagInput().trim() !== '');

  protected onEnter(event: Event) {
    event.preventDefault();
    if (!this.awaitingSuggestions()) this.commit();
  }

  /** Moves the typed text (or a picked suggestion) into the list. */
  protected commit(tag?: string) {
    const candidate = (tag ?? this.tagInput()).trim();
    if (!candidate) return;
    if (!this.validationService.validateTag(candidate).valid) return;

    if (this.disallowed().includes(candidate)) {
      this.rejected.emit(candidate);
      return;
    }
    if (!this.validationService.validateTagsArray([...this.value(), candidate]).valid) return;

    this.formModel.set({ content:'' })
    if (this.value().includes(candidate)) this.repeated.emit();
    else this.value.update(tags => [...tags, candidate]);
  }

  protected remove(tag: string) {
    this.value.update(tags => tags.filter(t => t !== tag));
  }  
}
