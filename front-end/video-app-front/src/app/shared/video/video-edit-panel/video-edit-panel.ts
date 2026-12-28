import { Component, signal, computed, effect, inject, DestroyRef, ChangeDetectionStrategy } from '@angular/core';
import { takeUntilDestroyed, toObservable, toSignal } from '@angular/core/rxjs-interop';
import { apply, form, FormField, required, submit } from '@angular/forms/signals';
import { MatDialogRef, MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatRadioModule } from '@angular/material/radio';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { firstValueFrom, Subscription } from 'rxjs';
import { BrowsedVideo } from '@core/api/browsing/browsing-api.model';
import { SearchField, SeriesFieldInput, SeriesOrderEntryInput } from '@core/graphql/generated/graphql';
import { BatchPanelVideoItem, SeriesEdit } from '@shared/series/series-edit.model';
import { UNKNOWN_AUTHOR } from '../unknown-author';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';
import { VideoMutationDetail, SeriesVideosDetail, VideoDetail } from '@core/api/catalog/catalog-api.model';
import { maxLengthRule } from '@shared/forms/form.rules';
import { seriesEditSchema } from '@shared/series/series-edit.rules';
import { tagListRule } from '@shared/tags/tag.rules';
import { ToastService } from '@core/toast/toast.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { ToastDisplayer } from "@shared/ui/toast-displayer/toast-displayer";
import { ToastType } from '@core/toast/toast.model';
import { SeriesNameInput } from '@shared/series/series-name-input/series-name-input';
import { SeriesReorderList } from '@shared/series/series-reorder-list/series-reorder-list';
import { TagChipInput } from '@shared/tags/tag-chip-input/tag-chip-input';
import { initialResultState } from '@core/graphql/result-state';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';

// VideoEditPanel requires: id, name, author, introduction, tags
export type EditableVideo = VideoDetail | BrowsedVideo;

export interface VideoEditPanelData {
  video: EditableVideo;
}

@Component({
  selector: 'app-video-edit-panel',
  imports: [
    FormField,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatAutocompleteModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatRadioModule,
    MatSlideToggleModule,
    ToastDisplayer,
    SeriesNameInput,
    SeriesReorderList,
    TagChipInput,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './video-edit-panel.html'
})
export class VideoEditPanel {
  private dialogRef: MatDialogRef<VideoEditPanel, VideoMutationDetail> = inject(MatDialogRef);
  readonly video: EditableVideo = inject<VideoEditPanelData>(MAT_DIALOG_DATA).video;
  private catalogApi = inject(CatalogApiService);
  private toastService = inject(ToastService);
  private videoUpdateEventService = inject(VideoUpdateEventService);
  private destroyRef = inject(DestroyRef);

  protected model = signal({
    name: this.video.name,
    author: this.video.author,
    introduction: this.video.introduction,
    tags: this.video.tags.map(tag => tag.name),
    series: {
      modify: false,
      action: 'set',
      name: this.video.seriesName ?? '',
      members: [],
    } as SeriesEdit,
  });

  editForm = form(
    this.model,
    path => {
      apply(path.tags, tagListRule);
      required(path.name, { message: 'Title is required' });
      maxLengthRule(path.name, VALIDATION_LIMITS.NAME_MAX_LENGTH);
      maxLengthRule(path.author, VALIDATION_LIMITS.AUTHOR_MAX_LENGTH);
      maxLengthRule(path.introduction, VALIDATION_LIMITS.INTRODUCTION_MAX_LENGTH);
      apply(path.series, seriesEditSchema);
    },
    { submission: { action: () => this.save() } },
  );

  /*
    Most recently confirmed series name: either the original name on check-in, or the last
    autocomplete suggestion the user picked. Typing into the input without picking a
    suggestion does not update this, so we can detect "user typed something new" and reset
    the list to just the current video.
  */
  private committedSeriesName = signal<string | null>(null);
  isLoadingSeriesMembers = signal<boolean>(false);
  /*
    The members being fetched belong to the committed name. Once the user departs from it
    they are stale, and letting them land would file a whole other series under the new name.
  */
  private membersSubscription?: Subscription;

  authorSuggestions = toSignal(
    this.catalogApi.getSuggestionsQuery(
      toObservable(computed(() => this.model().author)),
      SearchField.Author
    ),
    { initialValue: initialResultState<string[]>([]) }
  );

  constructor() {
    effect(() => {
      const typed = this.model().series.name;
      const committed = this.committedSeriesName();
      // Only a committed name can be departed from; a blank slate has nothing to reset.
      if (committed === null) return;
      if (typed !== committed) {
        this.stopLoadingSeriesMembers();
        this.committedSeriesName.set(null);
        this.setSeriesMembers([this.currentVideoAsItem()]);
      }
    });
  }

  private setSeriesMembers(members: BatchPanelVideoItem[]) {
    this.model.update(current => ({ ...current, series: { ...current.series, members } }));
  }

  protected onSeriesMembersChange(members: BatchPanelVideoItem[]) {
    this.setSeriesMembers(members);
  }

  onModifySeriesToggle(checked: boolean) {
    if (!checked) {
      // Revert any staged changes.
      this.stopLoadingSeriesMembers();
      this.committedSeriesName.set(null);
      this.model.update(current => ({
        ...current,
        series: {
          ...current.series,
          action: 'set',
          name: this.video.seriesName ?? '',
          members: [],
        },
      }));
      return;
    }

    const existingName = this.video.seriesName ?? '';
    if (existingName) {
      this.committedSeriesName.set(existingName);
      this.loadSeriesMembers(existingName);
    } else {
      this.committedSeriesName.set(null);
      this.setSeriesMembers([this.currentVideoAsItem()]);
    }
  }

  protected onSeriesSuggestionPicked(name: string) {
    this.committedSeriesName.set(name);
    this.loadSeriesMembers(name);
  }

  protected selectAuthorSuggestion(author: string) {
    this.model.update(current => ({ ...current, author }));
  }

  private currentVideoAsItem(): BatchPanelVideoItem {
    return {
      id: this.video.id,
      name: this.video.name,
      seriesName: this.video.seriesName ?? null,
      seriesOrder: this.video.seriesOrder ?? null,
    };
  }

  private stopLoadingSeriesMembers() {
    this.membersSubscription?.unsubscribe();
    this.isLoadingSeriesMembers.set(false);
  }

  private loadSeriesMembers(name: string) {
    this.membersSubscription?.unsubscribe();
    this.isLoadingSeriesMembers.set(true);
    this.membersSubscription = this.catalogApi.getSeriesVideosQuery(name)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          if (result.loading) return;
          this.isLoadingSeriesMembers.set(false);
          const fetched = (result.data ?? []) as SeriesVideosDetail;
          const currentItem = this.currentVideoAsItem();

          const sorted = [...fetched].sort((a, b) => {
            const ao = a.seriesOrder ?? Number.POSITIVE_INFINITY;
            const bo = b.seriesOrder ?? Number.POSITIVE_INFINITY;
            if (ao !== bo) return ao - bo;
            return a.name.localeCompare(b.name);
          });
          const mapped: BatchPanelVideoItem[] = sorted.map(v => ({
            id: v.id,
            name: v.name,
            seriesName: name,
            seriesOrder: v.seriesOrder ?? null,
          }));
          // Ensure the current video is in the list (append if missing).
          if (!mapped.some(m => m.id === currentItem.id)) {
            mapped.push(currentItem);
          }
          this.setSeriesMembers(mapped);
        },
        error: () => {
          this.isLoadingSeriesMembers.set(false);
          this.setSeriesMembers([this.currentVideoAsItem()]);
        },
      });
  }

  private buildSeriesInput(): SeriesFieldInput | undefined {
    const series = this.model().series;
    if (!series.modify) return undefined;
    if (series.action === 'clear') return { clear: true };

    const name = series.name.trim();
    if (!name) return { clear: true };

    const orders: SeriesOrderEntryInput[] = series.members.map((item, index) => ({
      videoId: item.id,
      order: index + 1,
    }));
    if (orders.length === 0) {
      // include the current video itself.
      orders.push({ videoId: this.video.id, order: 1 });
    }
    return { clear: false, name, orders };
  }

  private affectedVideoIds(seriesInput: SeriesFieldInput | undefined): string[] {
    const ids = new Set<string>([this.video.id]);
    for (const entry of seriesInput?.orders ?? []) {
      ids.add(entry.videoId);
    }
    return Array.from(ids);
  }

  /** The series the edit writes to: the one joined and the one the video leaves. */
  private changedSeriesNames(seriesInput: SeriesFieldInput | undefined): string[] {
    if (!seriesInput) return [];
    const names = [seriesInput.name, this.video.seriesName].filter(name => !!name) as string[];
    return [...new Set(names)];
  }

  handleSave() {
    if (this.editForm().submitting()) return;
    submit(this.editForm);
  }

  private async save(): Promise<null> {
    const draft = this.model();
    const seriesInput = this.buildSeriesInput();

    try {
      const result = await firstValueFrom(
        this.catalogApi.updateVideoMetadataMutation(
          this.video.id,
          draft.tags,
          draft.name,
          draft.introduction,
          draft.author || UNKNOWN_AUTHOR,
          seriesInput,
        ).pipe(takeUntilDestroyed(this.destroyRef)),
        { defaultValue: null },
      );

      // The dialog was destroyed before the mutation answered; nothing left to report to.
      if (result === null) return null;

      if (result.data?.success) {
        this.videoUpdateEventService.emitUpdated(
          this.affectedVideoIds(seriesInput),
          this.changedSeriesNames(seriesInput)
        );
        this.toastService.emitNewToast('Video information updated successfully.', ToastType.Success);
        this.dialogRef.close(result.data);
      } else {
        // update failed, keep the dialog open for user to retry
        this.toastService.emitNewToast('Failed to update video metadata.', ToastType.Error);
      }
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : String(err);
      this.toastService.emitNewToast('Error updating video metadata: ' + message, ToastType.Error);
    }

    return null;
  }

  handleCancel() {
    this.dialogRef.close();
  }
}
