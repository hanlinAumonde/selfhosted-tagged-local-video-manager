import {
  afterNextRender,
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  ElementRef,
  inject,
  Injector,
  signal,
  viewChildren,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subscription } from 'rxjs';
import { MatDialogRef, MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatRadioModule } from '@angular/material/radio';
import { MatTooltipModule } from '@angular/material/tooltip';
import { formatFileSize } from '@shared/ui/format';
import { MigrationTrackerService } from '../migration-tracker.service';
import { ToastService } from '@core/toast/toast.service';
import { ToastType } from '@core/toast/toast.model';
import { BrowsingApiService } from '@core/api/browsing/browsing-api.service';
import { ConflictStrategy } from '../migration.model';
import { MigrationApiService } from '@core/api/migration/migration-api.service';
import { CreateMigrationDetail, MigrationPreflightDetail, MigrationPreflightItem } from '@core/api/migration/migration-api.model';
import { initialResultState, ResultState } from '@core/graphql/result-state';
import { ToastDisplayer } from '@shared/ui/toast-displayer/toast-displayer';
import { NewFolderRow } from '../new-folder-row/new-folder-row';

export interface MigrationSourceVideo {
  id: string;
  name: string;
  size: number;
}

/** One video is a single migration; more than one become a batch. */
export interface MigrationPanelData {
  videos: MigrationSourceVideo[];
  sourceCurrentDir: string;
}

type Step = 'select' | 'preflight';

/** Path segments naming a category and one of its mounts: the first real directory. */
const MOUNT_DEPTH = 2;

@Component({
  selector: 'app-migration-panel',
  imports: [
    MatDialogModule,
    MatButtonModule,
    MatIconModule,
    MatProgressBarModule,
    MatRadioModule,
    MatTooltipModule,
    NewFolderRow,
    ToastDisplayer,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './migration-panel.html'
})
export class MigrationPanel {
  private data = inject<MigrationPanelData>(MAT_DIALOG_DATA);
  private dialogRef = inject(MatDialogRef<MigrationPanel>);
  private browsingApi = inject(BrowsingApiService);
  private migrationApi = inject(MigrationApiService);
  private destroyRef = inject(DestroyRef);
  private injector = inject(Injector);
  private toastService = inject(ToastService);
  private migrationTracker = inject(MigrationTrackerService);

  // --- Source Info ---
  readonly videos = this.data.videos;
  readonly sourceVideoName = this.videos.length > 1 ? `${this.videos.length} videos` : this.videos[0].name;
  readonly sourceFileSize = this.videos.reduce((sum, video) => sum + video.size, 0);
  readonly sourceCurrentDir = this.data.sourceCurrentDir;
  private readonly nameById = new Map(this.videos.map(video => [video.id, video.name]));

  // --- Step Management ---
  currentStep = signal<Step>('select');

  // --- Step 1: Target Path Selection ---
  browsePath = signal<string[]>([]);
  subdirectories = signal<ResultState<string[]>>(initialResultState([]));
  selectedTargetDir = signal<string | null>(null);
  dirFilter = signal('');
  sortAscending = signal(true);
  namingNewFolder = signal(false);
  private folderRows = viewChildren<ElementRef<HTMLElement>>('folderRow');
  private browseSubscription?: Subscription;

  /** The root and a category only list what is configured; files cannot be put there. */
  readonly inRealDirectory = computed(() => this.browsePath().length >= MOUNT_DEPTH);

  readonly visibleDirs = computed(() =>
    (this.subdirectories().data ?? [])
      .filter(name => this.matchesFilter(name))
      .sort((a, b) => this.sortAscending() ? a.localeCompare(b) : b.localeCompare(a)));

  // --- Step 2: Preflight Results ---
  preflight = signal<MigrationPreflightDetail | null>(null);
  preflightLoading = signal(false);
  conflictStrategy = signal<ConflictStrategy | null>(null);

  /*
    Only the files that passed are sent, one video or many alike: creation skips a file
    failing a check, but the panel already knows which ones will and says why up front.
  */
  readonly readyItems = computed(() =>
    this.preflight()?.items.filter(item => item.result.valid && !item.result.conflictExists) ?? []);
  readonly conflictItems = computed(() =>
    this.preflight()?.items.filter(item => item.result.valid && item.result.conflictExists) ?? []);
  readonly excludedItems = computed(() =>
    this.preflight()?.items.filter(item => !item.result.valid) ?? []);

  constructor() {
    this.browseTargetDirectory([]);
  }

  // ─── Target Directory Browsing ─────────────────────────────────────

  browseTargetDirectory(path: string[]) {
    this.browsePath.set(path);
    // The keyword was typed against the previous listing; carrying it over would hide the new one.
    this.dirFilter.set('');
    this.namingNewFolder.set(false);
    this.subdirectories.set(initialResultState([]));
    // A slower listing for a directory the user already left would otherwise land after
    // the one they navigated to and overwrite it.
    this.browseSubscription?.unsubscribe();
    const relativePath = path.length > 0 ? path.join('/') : undefined;
    this.browseSubscription = this.browsingApi.listSubdirectoriesQuery(relativePath)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          this.subdirectories.set(result);
        }
      });
  }

  navigateInto(dirName: string) {
    const newPath = [...this.browsePath(), dirName];
    this.browseTargetDirectory(newPath);
  }

  navigateToBreadcrumb(index: number) {
    const newPath = this.browsePath().slice(0, index);
    this.browseTargetDirectory(newPath);
  }

  selectCurrentDirectory() {
    if (!this.inRealDirectory()) return;
    this.selectedTargetDir.set(this.browsePath().join('/'));
  }

  toggleSort() {
    this.sortAscending.update(asc => !asc);
  }

  /** Added to the list as it stands: asking the backend again would only make it blink. */
  addCreatedFolder(name: string) {
    this.namingNewFolder.set(false);
    this.subdirectories.update(state => ({ ...state, data: [...(state.data ?? []), name] }));
    if (!this.matchesFilter(name)) this.dirFilter.set('');

    afterNextRender(() => {
      this.folderRows()[this.visibleDirs().indexOf(name)]?.nativeElement
        .scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }, { injector: this.injector });
  }

  private matchesFilter(name: string): boolean {
    return name.toLowerCase().includes(this.dirFilter().trim().toLowerCase());
  }

  // ─── Preflight ─────────────────────────────────────────────────────

  runPreflight() {
    const targetDir = this.selectedTargetDir();
    if (!targetDir) return;

    this.preflightLoading.set(true);
    this.migrationApi.migrationPreflightMutation({
      sourceVideoIds: this.videos.map(video => video.id),
      targetDirRelativePath: { relativePath: targetDir },
    })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          this.preflightLoading.set(false);
          if (result.data) {
            this.preflight.set(result.data);
            this.currentStep.set('preflight');
            if (this.conflictItems().length > 0) {
              this.conflictStrategy.set('rename');
            }
          }
        },
        error: () => {
          this.preflightLoading.set(false);
        }
      });
  }

  // ─── Start Migration ───────────────────────────────────────────────

  startMigration() {
    const targetDir = this.selectedTargetDir();
    if (!targetDir) return;

    const strategy = this.conflictItems().length > 0 ? this.conflictStrategy() : null;
    const sent = strategy === 'skip' ? this.readyItems() : [...this.readyItems(), ...this.conflictItems()];

    this.migrationApi.createMigrationMutation({
      sourceVideoIds: sent.map(item => item.sourceVideoId),
      targetDirRelativePath: { relativePath: targetDir },
      conflictStrategy: strategy ?? undefined,
    })
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          if (!result.data) return;
          this.reportCreation(result.data);
          if (result.data.migrationId) {
            this.migrationTracker.trackMigration(result.data.migrationId, result.data.tasks);
            this.dialogRef.close(true);
          }
        }
      });
  }

  private reportCreation(creation: CreateMigrationDetail) {
    const skipped = creation.skipped
      .map(skip => `${this.nameOf(skip.sourceVideoId)}: ${skip.reason}`)
      .join('; ');
    const created = creation.tasks.length === 1 ? '1 migration task' : `${creation.tasks.length} migration tasks`;

    if (!creation.migrationId) {
      this.toastService.emitNewToast(`No migration task was created. ${skipped}`, ToastType.Error);
    } else if (skipped) {
      this.toastService.emitNewToast(
        `${created} created, ${creation.skipped.length} skipped. ${skipped}`,
        ToastType.Warning
      );
    } else {
      this.toastService.emitNewToast(
        `${created} created. You can view the progress in the task management panel.`,
        ToastType.Success
      );
    }
  }

  // ─── Navigation ────────────────────────────────────────────────────

  goBackToSelect() {
    this.currentStep.set('select');
    this.preflight.set(null);
    this.conflictStrategy.set(null);
  }

  closeDialog() {
    this.dialogRef.close(false);
  }

  // ─── Helpers ───────────────────────────────────────────────────────

  formatSize(bytes: number | string): string {
    return formatFileSize(bytes);
  }

  nameOf(videoId: string): string {
    return this.nameById.get(videoId) ?? videoId;
  }

  /** Why a file is left out of the migration, for the list of excluded files. */
  exclusionReason(item: MigrationPreflightItem): string {
    if (item.result.sameLocation) return 'already in the target directory';
    if (item.result.alreadyMigrating) return 'already being migrated';
    return item.result.errorMessage ?? 'failed the checks';
  }

  canProceedPreflight(): boolean {
    const preflight = this.preflight();
    if (!preflight || preflight.spaceSufficient === false) return false;
    if (this.conflictItems().length === 0) return this.readyItems().length > 0;
    const strategy = this.conflictStrategy();
    if (!strategy) return false;
    return strategy !== 'skip' || this.readyItems().length > 0;
  }
}
