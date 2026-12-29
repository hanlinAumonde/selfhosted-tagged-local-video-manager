import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { form, FormField, FormRoot, readonly } from '@angular/forms/signals';
import { MatIconModule } from '@angular/material/icon';
import { firstValueFrom } from 'rxjs';
import { BrowsingApiService } from '@core/api/browsing/browsing-api.service';
import { ToastService } from '@core/toast/toast.service';
import { ToastType } from '@core/toast/toast.model';
import { folderNameRule } from '@shared/forms/folder-name.rules';

/** The last row of a folder list while the user names a new folder to add to it. */
@Component({
  selector: 'app-new-folder-row',
  imports: [FormField, FormRoot, MatIconModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './new-folder-row.html',
  host: { class: 'block', '(keydown.escape)': 'onEscape($event)' },
})
export class NewFolderRow {
  /** The directory the folder goes into, in DB path format. */
  readonly parentPath = input.required<string>();
  /** The name of the folder that now exists. */
  readonly created = output<string>();
  readonly cancelled = output<void>();

  private browsingApi = inject(BrowsingApiService);
  private toastService = inject(ToastService);
  private destroyRef = inject(DestroyRef);
  private host = inject<ElementRef<HTMLElement>>(ElementRef);
  private nameInput = viewChild.required<ElementRef<HTMLInputElement>>('nameInput');

  private model = signal({ name: '' });
  private requesting = signal(false);

  folderForm = form(
    this.model,
    path => {
      folderNameRule(path.name);
      // Read-only rather than disabled: a disabled field loses the focus, and with it
      // Escape would close the whole dialog and a refused name could not just be retyped.
      readonly(path.name, () => this.requesting());
    },
    { submission: { action: () => this.createDirectory() } },
  );

  constructor() {
    afterNextRender(() => {
      this.nameInput().nativeElement.focus({ preventScroll: true });
      this.reveal('smooth');
    });
  }

  /** Also needed on typing: it cuts a smooth scroll short, with only the field in view. */
  reveal(behavior: ScrollBehavior) {
    this.host.nativeElement.scrollIntoView({ behavior, block: 'nearest' });
  }

  /** Escape gives up the row; let through, it would close the dialog around it. */
  onEscape(event: Event) {
    event.stopPropagation();
    if (!this.requesting()) this.cancelled.emit();
  }

  private async createDirectory(): Promise<null> {
    this.requesting.set(true);
    // Not tied to this row's lifetime: leaving the directory does not undo the request, so
    // its outcome is still worth a toast.
    const result = await firstValueFrom(
      this.browsingApi.createDirectoryMutation(this.parentPath(), this.model().name.trim()),
      { defaultValue: null },
    );
    this.requesting.set(false);

    if (result?.data?.success) {
      this.toastService.emitNewToast(`Folder "${result.data.name}" created.`, ToastType.Success);
      if (!this.destroyRef.destroyed) this.created.emit(result.data.name);
    } else if (!result?.error) {
      // A request error has already raised its own toast.
      this.toastService.emitNewToast('Failed to create the folder.', ToastType.Error);
    }
    return null;
  }
}
