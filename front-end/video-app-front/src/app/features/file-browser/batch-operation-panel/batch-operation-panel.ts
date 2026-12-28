import { Component, computed, DestroyRef, effect, inject, signal, ChangeDetectionStrategy } from '@angular/core';
import { takeUntilDestroyed, toObservable, toSignal } from '@angular/core/rxjs-interop';
import { apply, form, FormField, submit } from '@angular/forms/signals';
import { MatDialogRef, MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatIconModule } from '@angular/material/icon';
import { MatRadioModule } from '@angular/material/radio';
import { MatExpansionModule } from '@angular/material/expansion';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatTooltipModule } from '@angular/material/tooltip';
import { takeWhile } from 'rxjs';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';
import {
  BatchResultType,
  RelativePathInput,
  SearchField,
  SeriesOperationInput,
  SeriesOrderEntryInput,
  VideosBatchOperationInput
} from '@core/graphql/generated/graphql';
import { initialResultState } from '@core/graphql/result-state';
import { maxLengthRule } from '@shared/forms/form.rules';
import { seriesEditSchema } from '@shared/series/series-edit.rules';
import { tagListRule } from '@shared/tags/tag.rules';
import { ToastService } from '@core/toast/toast.service';
import { ToastDisplayer } from "@shared/ui/toast-displayer/toast-displayer";
import { BatchPanelVideoItem, SeriesEdit } from '@shared/series/series-edit.model';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { ToastType } from '@core/toast/toast.model';
import { SeriesNameInput } from '@shared/series/series-name-input/series-name-input';
import { SeriesReorderList } from '@shared/series/series-reorder-list/series-reorder-list';
import { TagChipInput } from '@shared/tags/tag-chip-input/tag-chip-input';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { BrowsingApiService } from '@core/api/browsing/browsing-api.service';

export interface BatchPanelData {
  mode: 'videos' | 'directory';
  videos?: Set<string>;
  videoItems?: ReadonlyArray<BatchPanelVideoItem>;
  selectedDirectoryPath?: string;
}

@Component({
  selector: 'app-batch-tags-panel',
  imports: [
    FormField,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatAutocompleteModule,
    MatIconModule,
    MatRadioModule,
    MatProgressSpinnerModule,
    MatExpansionModule,
    MatProgressBarModule,
    MatSlideToggleModule,
    MatTooltipModule,
    ToastDisplayer,
    SeriesNameInput,
    SeriesReorderList,
    TagChipInput,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './batch-operation-panel.html'
})
export class BatchOperationPanel {
  private dialogRef = inject(MatDialogRef<BatchOperationPanel>);
  private data = inject<BatchPanelData>(MAT_DIALOG_DATA);
  private catalogApi = inject(CatalogApiService);
  private browsingApi = inject(BrowsingApiService);
  private toastService = inject(ToastService);
  private videoUpdateEventService = inject(VideoUpdateEventService);
  private destroyRef = inject(DestroyRef);

  readonly isVideoMode = this.data.mode === 'videos';
  readonly videoIds = this.data.videos ?? new Set<string>();
  readonly directoryPath = this.data.selectedDirectoryPath ?? '';

  /*
    The one series every selected video already belongs to, or null when they disagree or
    some belong to none. It seeds the name field, so opening the panel on a series and
    reordering it does not first require retyping the name it is already in.
  */
  private readonly sharedSeriesName = BatchOperationPanel.sharedSeries(this.data.videoItems ?? []);

  private static sharedSeries(items: ReadonlyArray<BatchPanelVideoItem>): string | null {
    if (items.length === 0) return null;
    const first = items[0].seriesName;
    if (!first) return null;
    return items.every(item => item.seriesName === first) ? first : null;
  }

  protected model = signal({
    author: '',
    addTags: [] as string[],
    removeTags: [] as string[],
    series: {
      modify: false,
      action: 'set',
      name: this.sharedSeriesName ?? '',
      // Initial order: by existing seriesOrder ascending, then by name.
      members: [...(this.data.videoItems ?? [])].sort((a, b) => {
        const aHas = a.seriesOrder !== null && a.seriesOrder !== undefined;
        const bHas = b.seriesOrder !== null && b.seriesOrder !== undefined;
        if (aHas && bHas) return (a.seriesOrder as number) - (b.seriesOrder as number);
        if (aHas) return -1;
        if (bHas) return 1;
        return a.name.localeCompare(b.name);
      }),
    } as SeriesEdit,
  });

  batchForm = form(
    this.model,
    path => {
      maxLengthRule(path.author, VALIDATION_LIMITS.AUTHOR_MAX_LENGTH);
      apply(path.addTags, tagListRule);
      apply(path.removeTags, tagListRule);
      apply(path.series, seriesEditSchema);
    },
    { submission: { action: () => this.save() } },
  );

  /** A tag already claimed by the other direction, which the backend would refuse. */
  conflictingTag = signal<string | null>(null);

  processingMessage = signal<string>('');

  authorSuggestions = toSignal(
    this.catalogApi.getSuggestionsQuery(
      toObservable(computed(() => this.model().author)),
      SearchField.Author
    ),
    { initialValue: initialResultState<string[]>([]) }
  );

  // Distinct existing series names among the selected videos.
  readonly existingSeriesNames = computed<string[]>(() => {
    const items = this.data.videoItems ?? [];
    const names = new Set<string>();
    for (const item of items) {
      if (item.seriesName) names.add(item.seriesName);
    }
    return Array.from(names).sort();
  });

  // Inline warning: user is reassigning videos that currently live in one or
  // more existing series to a new name. Suppressed when clearing.
  readonly seriesConflictWarning = computed<string | null>(() => {
    if (!this.isVideoMode) return null;
    const series = this.model().series;
    if (!series.modify) return null;
    if (series.action !== 'set') return null;
    const target = series.name.trim();
    if (!target) return null;
    const existing = this.existingSeriesNames().filter(n => n !== target);
    if (existing.length === 0) return null;
    if (existing.length === 1) {
      return `Selected videos currently belong to series "${existing[0]}". Saving will move them into "${target}".`;
    }
    return `Selected videos currently span ${existing.length} series (${existing.join(', ')}). Saving will move them all into "${target}".`;
  });

  /*
    What the selection's current series membership is, for the untouched state. The panel
    otherwise says nothing about it, so reordering a series looks like assigning a new one.
  */
  readonly currentSeriesSummary = computed<string | null>(() => {
    if (!this.isVideoMode) return null;
    const items = this.data.videoItems ?? [];
    if (items.length === 0) return null;
    if (this.sharedSeriesName) {
      return `All ${items.length} selected videos are in series "${this.sharedSeriesName}".`;
    }
    const existing = this.existingSeriesNames();
    if (existing.length === 0) return 'None of the selected videos belong to a series.';
    const someHaveNone = items.some(item => !item.seriesName);
    return `Selected videos span ${existing.length} series (${existing.join(', ')})${someHaveNone ? ' and videos with none' : ''}.`;
  });

  /** True while the panel is reordering the series the selection already shares. */
  readonly isReorderingSharedSeries = computed(() =>
    this.sharedSeriesName !== null && this.model().series.name.trim() === this.sharedSeriesName
  );

  hasSeriesOperation = computed(() => {
    if (!this.isVideoMode) return false;
    const series = this.model().series;
    if (!series.modify) return false;
    if (series.action === 'clear') return true;
    return series.name.trim() !== '';
  });

  isInvalid = computed(() => {
    if (this.batchForm().invalid()) return true;
    if (!this.isVideoMode) return false;
    const draft = this.model();
    const hasAny =
      draft.addTags.length > 0 ||
      draft.removeTags.length > 0 ||
      draft.author.trim() !== '' ||
      this.hasSeriesOperation();
    return !hasAny;
  });

  constructor() {
    effect(() => {
      const conflict = this.conflictingTag();
      if (conflict === null) return;
      const draft = this.model();
      // The warning stands only while the tag is still claimed by one of the lists.
      if (!draft.addTags.includes(conflict) && !draft.removeTags.includes(conflict)) {
        this.conflictingTag.set(null);
      }
    });
  }

  protected onSeriesMembersChange(members: BatchPanelVideoItem[]) {
    this.model.update(current => ({ ...current, series: { ...current.series, members } }));
  }

  protected selectAuthorSuggestion(author: string) {
    this.model.update(current => ({ ...current, author }));
  }

  private buildSeriesOperation(): SeriesOperationInput | undefined {
    if (!this.isVideoMode) return undefined;
    const series = this.model().series;
    if (!series.modify) return undefined;
    if (series.action === 'clear') return { clear: true };

    const name = series.name.trim();
    if (!name) return undefined;
    const orders: SeriesOrderEntryInput[] = series.members.map((item, index) => ({
      videoId: item.id,
      order: index + 1,
    }));
    return { clear: false, name, orders };
  }

  /** The series the operation writes to: the one joined and every one the selection leaves. */
  private changedSeriesNames(operation: SeriesOperationInput | undefined): string[] {
    if (!operation) return [];
    const left = this.existingSeriesNames();
    return operation.name ? [...new Set([operation.name, ...left])] : left;
  }

  handleSave() {
    if (this.batchForm().submitting()) return;
    submit(this.batchForm);
  }

  private save(): Promise<null> {
    const draft = this.model();
    const seriesOperation = this.buildSeriesOperation();
    const hasTags = draft.addTags.length > 0 || draft.removeTags.length > 0;
    const hasAuthor = draft.author.trim() !== '';

    if (this.isVideoMode && !hasTags && !hasAuthor && !seriesOperation) return Promise.resolve(null);

    const tagsOperation = hasTags
      ? { addTags: draft.addTags, removeTags: draft.removeTags }
      : undefined;
    const author = hasAuthor ? draft.author.trim() : undefined;
    const relativePath: RelativePathInput = this.isVideoMode ? {} : { relativePath: this.directoryPath };

    /*
      Unlike the other panels this is a subscription that reports progress before it
      finishes, so it is wrapped rather than awaited directly: the promise settles when the
      stream ends, which is what keeps submitting() true for the whole operation.
    */
    return new Promise<null>(resolve => {
      this.browsingApi.batchUpdateVideosSubscription({
        videoIds: Array.from(this.videoIds),
        relativePath: relativePath,
        tagsOperation: tagsOperation,
        author: author,
        seriesOperation: seriesOperation,
      } as VideosBatchOperationInput).pipe(
        takeWhile(result => result.data?.result?.resultType === undefined, true),
        takeUntilDestroyed(this.destroyRef)
      )
      .subscribe({
        next: (result) => {
          if (result.data?.result?.resultType === undefined && result.data?.status) {
            this.processingMessage.set(result.data.status);
          } else if (result.data?.result?.resultType) {
            this.processingMessage.set('');
            const resultType = result.data.result.resultType;
            switch (resultType) {
              case BatchResultType.Success:
              case BatchResultType.PartialSuccess:
                this.videoUpdateEventService.emitUpdated(
                  Array.from(this.videoIds),
                  this.changedSeriesNames(seriesOperation)
                );
                if (resultType === BatchResultType.PartialSuccess) {
                  this.toastService.emitNewToast(
                    `Batch update completed with partial success, some videos may not have been updated.
                    \nMessage: ${result.data.result.message ?? 'No additional information provided.'}`,
                    ToastType.Warning
                  );
                } else {
                  this.toastService.emitNewToast('Batch update completed successfully.', ToastType.Success);
                }
                this.dialogRef.close(true);
                break;
              case BatchResultType.AlreadyUpToDate:
                this.toastService.emitNewToast(
                  'All selected videos are already up to date. No changes were made.',
                  ToastType.Warning
                );
                break;
              case BatchResultType.Failure:
                this.toastService.emitNewToast(
                  `Batch update failed: ${result.data.result.message ?? 'No additional information provided.'}`,
                  ToastType.Error
                );
                break;
            }
          } else {
            this.toastService.emitNewToast('Batch update failed. Please try again.', ToastType.Error);
            this.processingMessage.set('');
          }
        },
        error: (err) => {
          this.toastService.emitNewToast('Error performing batch update: ' + err.message, ToastType.Error);
          resolve(null);
        },
        complete: () => resolve(null),
      });
    });
  }

  handleCancel() {
    this.dialogRef.close();
  }
}
