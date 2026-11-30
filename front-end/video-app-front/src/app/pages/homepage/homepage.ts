import { Component, inject, ChangeDetectionStrategy } from '@angular/core';
import { VideoCard } from '../../shared/components/video-card/video-card';
import { MatButtonModule } from '@angular/material/button';
import { GqlService } from '../../services/GQL-service/GQL.service';
import { Router, RouterModule } from '@angular/router';
import {
  SearchFrom,
  VideoSortOption
} from '../../core/graphql/generated/graphql';
import { SearchPageParam } from '../../shared/models/search.model';
import { environment } from '../../../environments/environment';
import { PageStateService } from '../../services/Page-state-service/page-state.service';
import { VideoUpdateEventService } from '../../services/video-update-event-service/video-update-event.service';
import { GetTopTagsDetail, SearchVideosDetail } from '../../shared/models/GQL-result.model';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { filter, Subject, switchMap } from 'rxjs';

@Component({
  selector: 'app-homepage',
  imports: [VideoCard, MatButtonModule, RouterModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './homepage.html',
})
export class Homepage {
  private gqlService = inject(GqlService);
  private router = inject(Router);
  private stateService = inject(PageStateService);
  private videoUpdateEventService = inject(VideoUpdateEventService);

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
    this.SearchTrigger.next(VideoSortOption.LastUpdate);
    this.SearchTrigger.next(VideoSortOption.MostViewed);
    this.tagsTrigger.next();

    /*
      Every rail, not just the ones showing a touched video: a rail's membership is what
      changes. A video watched elsewhere may climb into "Most Viewed", and a directory
      deletion carries no ids at all.
    */
    this.videoUpdateEventService.onEvent()
      .pipe(takeUntilDestroyed())
      .subscribe(() => {
        this.SearchTrigger.next(VideoSortOption.LastUpdate);
        this.SearchTrigger.next(VideoSortOption.MostViewed);
        this.tagsTrigger.next();
      });
  }

  OnMoreClick(section: 'lastUpdate' | 'mostViewed'){
    const sortBy = section === 'mostViewed' ? VideoSortOption.MostViewed : VideoSortOption.LastUpdate;
    this.stateService.clearState(environment.searchpage_api + environment.refreshKey, false);
    this.router.navigate([environment.searchpage_api], {
      state: { sortBy } as SearchPageParam,
      queryParams: { currentPageNumber: 1 }
    });
  }

  onTagClick(tagName: string) {
    this.stateService.setState<SearchPageParam>(environment.searchpage_api, { tags: [tagName] }, true);
  }
}
