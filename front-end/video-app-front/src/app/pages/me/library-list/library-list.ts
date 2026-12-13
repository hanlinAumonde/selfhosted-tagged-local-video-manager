import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { combineLatest, map, startWith, switchMap, tap } from 'rxjs';
import { GqlService } from '../../../services/GQL-service/GQL.service';
import { VideoUpdateEventService } from '../../../services/video-update-event-service/video-update-event.service';
import { Pagination } from '../../../shared/components/pagination/pagination';
import { VideoCard } from '../../../shared/components/video-card/video-card';
import { ResultState, SearchVideosDetail } from '../../../shared/models/GQL-result.model';
import { LibraryListKind } from '../../../shared/models/search.model';
import { leavePagePastEnd, pageIn, totalPagesOf } from '../../../shared/paged-list';

const TEXT: Record<LibraryListKind, { heading: string; empty: string }> = {
  loved: { heading: 'Loved videos', empty: 'You have not loved any video yet' },
  history: { heading: 'Watch history', empty: 'You have not watched any video yet' },
};

/** The profile page's Loved and History lists: the same page over two queries. */
@Component({
  selector: 'app-library-list',
  imports: [Pagination, VideoCard],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './library-list.html',
})
export class LibraryList {
  private gqlService = inject(GqlService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private events = inject(VideoUpdateEventService);

  readonly list: LibraryListKind = this.route.snapshot.data['list'];
  readonly text = TEXT[this.list];

  private page$ = this.route.queryParamMap.pipe(map(pageIn));

  currentPage = toSignal(this.page$, { initialValue: 1 });

  /*
    Any change, not just one to a video on screen: what the list holds is what changes. A
    video unloved in another tab leaves the Loved list; a deletion shifts every page.
  */
  results = toSignal<ResultState<SearchVideosDetail | null>, ResultState<SearchVideosDetail | null>>(
    combineLatest([this.page$, this.events.onEvent().pipe(startWith(null))]).pipe(
      switchMap(([page]) => this.gqlService.myLibraryQuery(this.list, page).pipe(
        tap(result => leavePagePastEnd(this.router, this.route, page, result)),
      )),
      takeUntilDestroyed(),
    ),
    { initialValue: this.gqlService.initialSignalData<SearchVideosDetail | null>(null) },
  );

  videos = computed(() => this.results().data?.videos ?? []);

  totalPages = computed(() => totalPagesOf(this.results().data));

  onPageChange(page: number) {
    void this.router.navigate([], { relativeTo: this.route, queryParams: { page } });
  }
}
