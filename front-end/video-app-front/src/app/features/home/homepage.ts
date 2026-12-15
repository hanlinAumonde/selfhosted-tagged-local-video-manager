import { Component, inject, ChangeDetectionStrategy, computed, signal } from '@angular/core';
import { VideoCard } from '@shared/video/video-card/video-card';
import { MatButtonModule } from '@angular/material/button';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatIconModule } from '@angular/material/icon';
import { TagChipInput } from '@shared/tags/tag-chip-input/tag-chip-input';
import { AuthService } from '@core/auth/auth.service';
import { APP_PATHS } from '@core/constants/app-paths';
import { RouterModule } from '@angular/router';
import { SearchFrom, VideoSortOption } from '@core/graphql/generated/graphql';
import { initialResultState } from '@core/graphql/result-state';
import { PageStateService } from '@core/storage/page-state.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { GetTopTagsDetail, SearchedVideo, SearchVideosDetail } from '@core/api/catalog/catalog-api.model';
import { VideoUpdateType } from '@core/events/video-update-event.model';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { filter, merge, startWith, Subject, switchMap } from 'rxjs';

const PICK_TAGS_STORAGE_PREFIX = 'homepage-pick-tags:';
/** Mirrors page_size_default.homepage_videos in the backend's config.yaml. */
const RANDOM_PICKS_BATCH_SIZE = 10;

@Component({
  selector: 'app-homepage',
  imports: [VideoCard, MatButtonModule, MatIconModule, MatTooltipModule, RouterModule, TagChipInput],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './homepage.html',
})
export class Homepage {
  private catalogApi = inject(CatalogApiService);
  private stateService = inject(PageStateService);
  private videoUpdateEventService = inject(VideoUpdateEventService);
  private authService = inject(AuthService);

  private readonly INITIAL_VIDEOS_SEARCH_RESULT : SearchVideosDetail = {
    videos: [],
    pagination: {
      size: 0,
      currentPageNumber: 0,
      totalCount: 0
    }
  }

  private SearchTrigger = new Subject<VideoSortOption>();
  private tagsTrigger = new Subject<void>();

  private triggerObservable(category: VideoSortOption) {
    return this.SearchTrigger.asObservable().pipe(
      filter(triggerCategory => triggerCategory === category)
    );
  }

  readonly videoSearchPage = APP_PATHS.videoSearch;
  readonly sorts = VideoSortOption;

  readonly placeholderCards = Array.from({ length: RANDOM_PICKS_BATCH_SIZE }, (_, i) => i);

  // Random Picks
  private readonly pickTagsKey = PICK_TAGS_STORAGE_PREFIX + (this.authService.currentUser()?.id ?? '');
  pickTags = signal<string[]>(this.loadPickTags());
  pickTagsOpen = signal(false);
  private randomTrigger = new Subject<string[]>();

  randomPicks = toSignal(
    this.randomTrigger.asObservable().pipe(
      switchMap(tags => this.catalogApi.randomVideosQuery(tags).pipe(
        startWith(initialResultState<SearchedVideo[]>([]))
      ))
    ),
    { initialValue: initialResultState<SearchedVideo[]>([]) }
  );

  poolShownWhole = computed(() => {
    const picks = this.randomPicks();
    return !picks.loading && (picks.data?.length ?? 0) < RANDOM_PICKS_BATCH_SIZE;
  });

  // Last Updated
  lastUpdatedVideos = toSignal(
    this.triggerObservable(VideoSortOption.LastUpdate).pipe(
      switchMap(() => this.catalogApi.searchVideosQuery(SearchFrom.FrontalPage, VideoSortOption.LastUpdate))
    ),
    { initialValue: initialResultState<SearchVideosDetail>(this.INITIAL_VIDEOS_SEARCH_RESULT) }
  );

  // Most Viewed
  mostViewedVideos = toSignal(
    this.triggerObservable(VideoSortOption.MostViewed).pipe(
      switchMap(() => this.catalogApi.searchVideosQuery(SearchFrom.FrontalPage, VideoSortOption.MostViewed))
    ),
    { initialValue: initialResultState<SearchVideosDetail>(this.INITIAL_VIDEOS_SEARCH_RESULT) }
  );

  // Top Tags
  topTags = toSignal(
    this.tagsTrigger.asObservable().pipe(
      switchMap(() => this.catalogApi.getTopTagsQuery())
    ),
    { initialValue: initialResultState<GetTopTagsDetail>([]) }
  );

  constructor() {
    // Initial triggers to load the first batch of data
    this.shuffle();
    this.SearchTrigger.next(VideoSortOption.LastUpdate);
    this.SearchTrigger.next(VideoSortOption.MostViewed);
    this.tagsTrigger.next();

    merge(this.videoUpdateEventService.onEvent(), this.videoUpdateEventService.onLocalEvent())
      .pipe(takeUntilDestroyed())
      .subscribe(event => {
        if (event.type === VideoUpdateType.Deleted) this.shuffle();
        this.SearchTrigger.next(VideoSortOption.LastUpdate);
        this.SearchTrigger.next(VideoSortOption.MostViewed);
        this.tagsTrigger.next();
      });
  }

  shuffle() {
    this.randomTrigger.next(this.pickTags());
  }

  setPickTags(tags: string[]) {
    this.pickTags.set(tags);
    this.stateService.setPreference(this.pickTagsKey, tags);
    this.shuffle();
  }

  private loadPickTags(): string[] {
    const saved = this.stateService.getPreference<unknown>(this.pickTagsKey);
    return Array.isArray(saved) ? saved.filter((tag): tag is string => typeof tag === 'string') : [];
  }
}
