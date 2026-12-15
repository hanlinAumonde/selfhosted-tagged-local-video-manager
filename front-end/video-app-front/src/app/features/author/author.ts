import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, ActivatedRouteSnapshot, Router, RouterLink } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { combineLatest, distinctUntilChanged, map, merge, startWith, switchMap, tap } from 'rxjs';
import { VideoSortOption } from '@core/graphql/generated/graphql';
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { VideoUpdateEventService } from '@core/events/video-update-event.service';
import { Pagination } from '@shared/ui/pagination/pagination';
import { VideoCard } from '@shared/video/video-card/video-card';
import { ResultState, initialResultState } from '@core/graphql/result-state';
import { SearchVideosDetail } from '@core/api/catalog/catalog-api.model';
import { leavePagePastEnd, pageIn, sortIn, totalPagesOf } from '@shared/ui/paged-list';

const SORT_OPTIONS = [
  { value: VideoSortOption.LastUpdate, label: 'Last Updated', icon: 'update' },
  { value: VideoSortOption.MostLoved, label: 'Most Loved', icon: 'favorite' },
  { value: VideoSortOption.MostViewed, label: 'Most Viewed', icon: 'visibility' },
];

function shownBy(route: ActivatedRouteSnapshot) {
  return {
    name: route.paramMap.get('name') ?? '',
    sortBy: sortIn(route.queryParamMap, SORT_OPTIONS),
    page: pageIn(route.queryParamMap),
  };
}

/** Every video of one author. The same for whoever looks at it, unlike the user's own `/me`. */
@Component({
  selector: 'app-author-page',
  imports: [MatIconModule, Pagination, RouterLink, VideoCard],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './author.html',
})
export class AuthorPage {
  private catalogApi = inject(CatalogApiService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private events = inject(VideoUpdateEventService);

  readonly sortOptions = SORT_OPTIONS;

  /*
    Going to another author changes the name and the query one after the other. Reading both
    from the snapshot, already complete by then, keeps one author's page from being asked
    for with the other's name.
  */
  private shown$ = merge(this.route.paramMap, this.route.queryParamMap).pipe(
    map(() => shownBy(this.route.snapshot)),
    distinctUntilChanged((a, b) => a.name === b.name && a.sortBy === b.sortBy && a.page === b.page),
  );
  shown = toSignal(this.shown$, { requireSync: true });

  /** Asked for again on any change of a video, which may join or leave this author. */
  results = toSignal<ResultState<SearchVideosDetail | null>, ResultState<SearchVideosDetail | null>>(
    combineLatest([this.shown$, this.events.onEvent().pipe(startWith(null))]).pipe(
      switchMap(([{ name, sortBy, page }]) => this.catalogApi.authorVideosQuery(name, sortBy, page).pipe(
        tap(result => leavePagePastEnd(this.router, this.route, page, result)),
      )),
    ),
    { initialValue: initialResultState<SearchVideosDetail | null>(null) },
  );

  videos = computed(() => this.results().data?.videos ?? []);
  totalPages = computed(() => totalPagesOf(this.results().data));
  hasNone = computed(() => !this.results().loading && !this.results().error && this.videos().length === 0);

  onPageChange(page: number) {
    void this.router.navigate([], { relativeTo: this.route, queryParams: { page }, queryParamsHandling: 'merge' });
  }
}
