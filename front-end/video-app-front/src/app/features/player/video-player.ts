import {
  Component,
  inject,
  signal,
  computed,
  effect,
  DestroyRef,
  ChangeDetectionStrategy
} from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { filter, take } from 'rxjs/operators';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatDialog } from '@angular/material/dialog';
import { APP_PATHS } from '@core/constants/app-paths';
import { VideoEditPanel } from '@shared/video/video-edit-panel/video-edit-panel';
import { SeriesPlaylist } from './series-playlist/series-playlist';
import { VideoPlayerHost } from './video-player-host/video-player-host';
import { DeleteCheckPanel } from '@shared/video/delete-check-panel/delete-check-panel';
import { ResultState, initialResultState } from '@core/graphql/result-state';
import { VideoDetail, VideoMutationDetail } from '@core/api/catalog/catalog-api.model';
import { VideoRecordViewDetail } from '@core/api/library/library-api.model';
import { UNKNOWN_AUTHOR } from '@core/constants/unknown-author';
import { environment } from '@env/environment';
import { Title } from '@angular/platform-browser';
import { ToastService } from '@core/toast/toast.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { VideoUpdateType } from '@core/events/video-update-event.model';
import { switchMap, EMPTY } from 'rxjs';
import { ToastType } from '@core/toast/toast.model';
import { AuthService } from '@core/auth/auth.service';
import { API_PATHS } from '@core/constants/api-paths';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { LibraryApiService } from '@core/api/library/library-api.service';
import { VideoEditPanelData, DeleteCheckPanelData, DeleteType } from '@shared/video/video.model';

@Component({
  selector: 'app-video-player',
  imports: [
    MatButtonModule,
    MatIconModule,
    MatChipsModule,
    MatProgressSpinnerModule,
    MatTooltipModule,
    RouterLink,
    SeriesPlaylist,
    VideoPlayerHost,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './video-player.html'
})
export class VideoPlayer {
  private route = inject(ActivatedRoute);
  private catalogApi = inject(CatalogApiService);
  private libraryApi = inject(LibraryApiService);
  private dialog = inject(MatDialog);
  private title = inject(Title);
  private toastService = inject(ToastService);
  private videoUpdateEventService = inject(VideoUpdateEventService);
  private router = inject(Router);
  private destroyRef = inject(DestroyRef);
  protected auth = inject(AuthService);
  private hasRecordedView = signal<boolean>(false);
  private videoDataLoaded = toSignal(this.route.data)

  readonly videoSearchPage = APP_PATHS.videoSearch;
  readonly authorPage = APP_PATHS.author;
  /** Empty and Unknown alike mean nobody named the author, so there is no page to link to. */
  author = computed(() => this.video().data?.author || UNKNOWN_AUTHOR);
  isAuthorKnown = computed(() => this.author() !== UNKNOWN_AUTHOR);
  readonly lockedEditHint = 'This video is being migrated and cannot be edited';
  readonly lockedDeleteHint = 'This video is being migrated and cannot be deleted';

  video = signal<ResultState<VideoDetail | null>>(initialResultState<VideoDetail | null>(null));
  
  videoId = computed(() => this.video().data?.id ?? null);

  videoStreamUrl = computed(() => {
    const id = this.videoId();
    return id ? environment.backend_api + API_PATHS.videoStream + id : '';
  });

  formattedViews = computed(() => {
    const count = this.video()?.data?.viewCount ?? 0;
    if (count < 1000) return count.toString();
    if (count < 1_000_000) return (count / 1000).toFixed(1).replace(/\.0$/, '') + 'K';
    return (count / 1_000_000).toFixed(1).replace(/\.0$/, '') + 'M';
  });

  constructor() {
    effect(() => {
      this.video.set(this.videoDataLoaded()!['video']);
      this.hasRecordedView.set(false);
    });

    effect(() => {
      const videoData = this.video().data;
      if (videoData) {
        this.title.setTitle(`${videoData.name} - Tagged Local Video App`);
      }
    })

    this.videoUpdateEventService.onEvent().pipe(
      takeUntilDestroyed(),
      switchMap(event => {
        const currentId = this.videoId();
        if (!currentId) return EMPTY;
        // Moving other videos of its series can renumber this one without naming it.
        const seriesName = this.video().data?.seriesName;
        const isSeriesChanged = !!seriesName && !!event.seriesNames?.includes(seriesName);
        if (!event.videoIds.includes(currentId) && !isSeriesChanged) return EMPTY;

        if (event.type === VideoUpdateType.Deleted) {
          this.toastService.emitNewToast(
            'The video you are watching has been deleted.', 
            ToastType.Warning
          );
          this.router.navigate(['/']);
          return EMPTY;
        }

        // Re-fetch video data for updates
        return this.catalogApi.getVideoByIdQuery(currentId);
      })
    ).subscribe(result => {
      if (!result.loading && result.data) {
        this.video.set(result);
      }
    });

    // A migration end names directories, not videos, and the page does not know the
    // video's path: a locked video asks again whether it is still locked.
    this.videoUpdateEventService.onLocalEvent().pipe(
      takeUntilDestroyed(),
      filter(event => event.type === VideoUpdateType.Migrated),
      switchMap(() => {
        const current = this.video().data;
        return current?.isLocked ? this.catalogApi.getVideoByIdQuery(current.id) : EMPTY;
      })
    ).subscribe(result => {
      if (!result.loading && result.data) {
        this.video.set(result);
      }
    });
  }

  recordView() {
    const id = this.videoId();
    if (this.hasRecordedView() || !id) return;

    this.hasRecordedView.set(true);
    this.libraryApi.recordVideoViewMutation(id)
      .pipe(take(1), takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (result) => {
          if (!result.data?.success) {
            this.toastService.emitNewToast('Failed to record video view', ToastType.Error);
          }else if(result.data.video){
            this.video.update(current => {
              if (!current.data) return current;
              return this.toVideoDetailResultState(result.data!, current);
            });
          }
        }
      });
  }

  onLovedClick() {
    const videoData = this.video().data;
    if (!videoData) return;

    this.libraryApi.setVideoLovedMutation(videoData.id, !videoData.loved)
    .pipe(take(1), takeUntilDestroyed(this.destroyRef))
    .subscribe({
      next: (result) => {
        const loved = result.data;
        if (loved) {
          this.videoUpdateEventService.emitUpdated([videoData.id]);
          this.video.update(current => current.data
            ? { ...current, data: { ...current.data, loved: loved.loved, lovedCount: loved.lovedCount } }
            : current);
        }else{
          this.toastService.emitNewToast('Failed to update loved status', ToastType.Error);
        }
      }
    });
  }

  onEditClick() {
    const videoData = this.video().data;
    if (!videoData) return;

    const dialogData: VideoEditPanelData = {
      video: videoData as VideoDetail,
    };

    const dialogRef = this.dialog.open(VideoEditPanel, {
      width: '600px',
      maxHeight: '90vh',
      data: dialogData,
    });

    dialogRef.afterClosed().subscribe(
      (result: VideoMutationDetail) => {
        if (result && result.video) {
          this.video.update(current => {
            return this.toVideoDetailResultState(result, current);
          });
        }
      }
    )
  }

  onDeleteClick(){
    const videoData = this.video().data;
    if (!videoData) return;

    const dialogData = {
      deleteType: DeleteType.Single,
      videoIds: new Set<string>([videoData.id])
    } as DeleteCheckPanelData;

    this.dialog.open(DeleteCheckPanel, {
      width: '400px',
      data: dialogData
    });
  }

  toVideoDetailResultState(updatedData: VideoMutationDetail | VideoRecordViewDetail, 
                           currentData: ResultState<VideoDetail | null>
                          ): ResultState<VideoDetail | null> {
    if('viewCount' in updatedData.video!){
      return {
        ...currentData,
        data: {
          ...currentData.data!,
          viewCount: updatedData.video!.viewCount!,
        }
      }
    }else{
      return {
        ...currentData,
        data: {
          ...currentData.data!,
          name: updatedData.video!.name!,
          introduction: updatedData.video!.introduction!,
          author: updatedData.video!.author!,
          tags: updatedData.video!.tags!,
          // The mutation returns these too; dropping them left the Series chip
          // showing the old name/order until an unrelated refetch happened to land.
          seriesName: updatedData.video!.seriesName,
          seriesOrder: updatedData.video!.seriesOrder,
        }
      }
    }
  }
}