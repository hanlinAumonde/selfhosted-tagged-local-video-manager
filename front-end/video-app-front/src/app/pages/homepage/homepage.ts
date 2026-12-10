import { Component, inject, ChangeDetectionStrategy, computed, signal } from '@angular/core';
import { VideoCard } from '../../shared/components/video-card/video-card';
import { MatButtonModule } from '@angular/material/button';
import { MatTooltipModule } from '@angular/material/tooltip';
import { MatIconModule } from '@angular/material/icon';
import { TagChipInput } from '../../shared/components/tag-chip-input/tag-chip-input';
import { AuthService } from '../../services/auth-service/auth.service';
import { GqlService } from '../../services/GQL-service/GQL.service';
import { Router, RouterModule } from '@angular/router';
import { SearchFrom, VideoSortOption } from '../../core/graphql/generated/graphql';
import { SearchPageParam } from '../../shared/models/search.model';
import { environment } from '../../../environments/environment';
import { PageStateService } from '../../services/Page-state-service/page-state.service';
import { VideoUpdateEventService } from '../../services/video-update-event-service/video-update-event.service';
import { GetTopTagsDetail, SearchedVideo, SearchVideosDetail } from '../../shared/models/GQL-result.model';
import { VideoUpdateType } from '../../shared/models/events.model';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { filter, merge, startWith, Subject, switchMap } from 'rxjs';

@Component({
  selector: 'app-homepage',
  imports: [VideoCard, MatButtonModule, MatIconModule, MatTooltipModule, RouterModule, TagChipInput],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './homepage.html',
})
export class Homepage {
  private gqlService = inject(GqlService);
  private router = inject(Router);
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

  searchPageApi = environment.searchpage_api;

  readonly placeholderCards = Array.from({ length: environment.RANDOM_PICKS_BATCH_SIZE }, (_, i) => i);

  // Random Picks
  private readonly pickTagsKey = environment.PICK_TAGS_STORAGE_PREFIX + (this.authService.currentUser()?.id ?? '');
  pickTags = signal<string[]>(this.loadPickTags());
  pickTagsOpen = signal(false);
  private randomTrigger = new Subject<string[]>();

  randomPicks = toSignal(
    this.randomTrigger.asObservable().pipe(
      switchMap(tags => this.gqlService.randomVideosQuery(tags).pipe(
        startWith(this.gqlService.initialSignalData<SearchedVideo[]>([]))
      ))
    ),
    { initialValue: this.gqlService.initialSignalData<SearchedVideo[]>([]) }
  );

  poolShownWhole = computed(() => {
    const picks = this.randomPicks();
    return !picks.loading && (picks.data?.length ?? 0) < environment.RANDOM_PICKS_BATCH_SIZE;
  });

  // Last Updated
  lastUpdatedVideos = toSignal(
    this.triggerObservable(VideoSortOption.LastUpdate).pipe(
      switchMap(() => this.gqlService.searchVideosQuery(SearchFrom.FrontalPage, VideoSortOption.LastUpdate))
    ),
    { initialValue: this.gqlService.initialSignalData<SearchVideosDetail>(this.INITIAL_VIDEOS_SEARCH_RESULT) }
  );

  // Most Viewed
  mostViewedVideos = toSignal(
    this.triggerObservable(VideoSortOption.MostViewed).pipe(
      switchMap(() => this.gqlService.searchVideosQuery(SearchFrom.FrontalPage, VideoSortOption.MostViewed))
    ),
    { initialValue: this.gqlService.initialSignalData<SearchVideosDetail>(this.INITIAL_VIDEOS_SEARCH_RESULT) }
  );

  // Top Tags
  topTags = toSignal(
    this.tagsTrigger.asObservable().pipe(
      switchMap(() => this.gqlService.getTopTagsQuery())
    ),
    { initialValue: this.gqlService.initialSignalData<GetTopTagsDetail>([]) }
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

  OnMoreClick(section: 'lastUpdate' | 'mostViewed'){
    const sortBy = section === 'mostViewed' ? VideoSortOption.MostViewed : VideoSortOption.LastUpdate;
    this.stateService.clearState(environment.searchpage_api + environment.refreshKey, 'tab');
    this.router.navigate([environment.searchpage_api], {
      state: { sortBy } as SearchPageParam,
      queryParams: { currentPageNumber: 1 }
    });
  }

  onTagClick(tagName: string) {
    this.stateService.setState<SearchPageParam>(environment.searchpage_api, { tags: [tagName] }, 'crossTab');
  }
}
