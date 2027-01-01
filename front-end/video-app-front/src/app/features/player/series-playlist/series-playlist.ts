import {
  AfterViewInit,
  Component,
  DestroyRef,
  effect,
  ElementRef,
  inject,
  input,
  signal,
  viewChildren,
  ChangeDetectionStrategy
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { APP_PATHS } from '@core/constants/app-paths';
import { ThumbnailService } from '@shared/video/thumbnail.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { ResultState, initialResultState } from '@core/graphql/result-state';
import { SeriesVideosDetail } from '@core/api/catalog/catalog-api.model';
import { VideoUpdateEvent } from '@core/events/video-update-event.model';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';

@Component({
  selector: 'app-series-playlist',
  imports: [RouterLink, MatIconModule, MatProgressSpinnerModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './series-playlist.html',
})
export class SeriesPlaylist implements AfterViewInit {
  private catalogApi = inject(CatalogApiService);
  private thumbnailService = inject(ThumbnailService);
  private videoUpdateEventService = inject(VideoUpdateEventService);
  private destroyRef = inject(DestroyRef);

  seriesName = input.required<string | null | undefined>();
  currentVideoId = input.required<string | null | undefined>();

  readonly defaultThumbnail = '/videoicon.png';

  seriesVideos = signal<ResultState<SeriesVideosDetail>>(
    initialResultState<SeriesVideosDetail>([])
  );

  private thumbnailCache = new Map<string, string>();
  thumbnailSrcById = signal<Record<string, string>>({});

  itemRefs = viewChildren<ElementRef<HTMLLIElement>>('itemRef');

  private reloadToken = signal(0);
  private loadedSeriesName: string | null = null;

  constructor() {
    effect((onCleanup) => {
      const name = this.seriesName();
      this.reloadToken();
      if (!name) {
        this.loadedSeriesName = null;
        this.seriesVideos.set(initialResultState<SeriesVideosDetail>([]));
        return;
      }

      const isRefresh = name === this.loadedSeriesName;
      this.loadedSeriesName = name;

      const sub = this.catalogApi.getSeriesVideosQuery(name).subscribe(result => {
        this.seriesVideos.update(previous => ({
          loading: result.loading && !isRefresh,
          error: result.error,
          data: result.data ?? (isRefresh ? previous.data : null),
        }));
        if (!result.loading && result.data) {
          this.loadThumbnails(result.data);
        }
      });
      onCleanup(() => sub.unsubscribe());
    });

    effect(() => {
      // scroll current into view when the list or current id changes
      const currentId = this.currentVideoId();
      const videos = this.seriesVideos().data;
      const refs = this.itemRefs();
      if (!currentId || !videos || refs.length === 0) return;
      queueMicrotask(() => this.scrollCurrentIntoView());
    });

    this.videoUpdateEventService.onEvent()
      .pipe(takeUntilDestroyed())
      .subscribe(event => {
        if (this.isAffected(event)) {
          this.reloadToken.update(token => token + 1);
        }
      });

    // Blob URLs pin their image in memory until revoked, long after the playlist is gone.
    this.destroyRef.onDestroy(() => {
      for (const url of this.thumbnailCache.values()) {
        if (url !== this.defaultThumbnail) URL.revokeObjectURL(url);
      }
    });
  }

  ngAfterViewInit() {
    this.scrollCurrentIntoView();
  }

  private isAffected(event: VideoUpdateEvent): boolean {
    // A video joining the series is not listed yet, so only the series name can tell.
    const name = this.seriesName();
    if (name && event.seriesNames?.includes(name)) return true;
    if (event.videoIds.length === 0) return false;
    const touched = new Set(event.videoIds);
    const currentId = this.currentVideoId();
    if (currentId && touched.has(currentId)) return true;
    return (this.seriesVideos().data ?? []).some(video => touched.has(video.id));
  }

  private scrollCurrentIntoView() {
    const currentId = this.currentVideoId();
    const videos = this.seriesVideos().data;
    const refs = this.itemRefs();
    if (!currentId || !videos || refs.length === 0) return;
    const index = videos.findIndex(v => v.id === currentId);
    if (index < 0 || index >= refs.length) return;
    refs[index].nativeElement.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  private loadThumbnails(videos: SeriesVideosDetail) {
    for (const v of videos) {
      if (this.thumbnailCache.has(v.id)) continue;
      this.thumbnailCache.set(v.id, this.defaultThumbnail);
      this.thumbnailService.getThumbnailUrl(v.id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
        next: (response) => {
          const blob = response.body;
          if (blob) {
            const url = URL.createObjectURL(blob);
            this.thumbnailCache.set(v.id, url);
            this.thumbnailSrcById.update(current => ({ ...current, [v.id]: url }));
          }
        }
      });
    }
  }

  thumbnailFor(videoId: string): string {
    return this.thumbnailSrcById()[videoId] ?? this.defaultThumbnail;
  }

  formatDuration(seconds: number | null | undefined): string {
    const total = seconds ?? 0;
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = Math.floor(total % 60);
    if (h > 0) {
      return `${h}:${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
    }
    return `${m}:${s.toString().padStart(2, '0')}`;
  }

  linkToVideo(videoId: string): string[] {
    return [APP_PATHS.video, videoId];
  }
}
