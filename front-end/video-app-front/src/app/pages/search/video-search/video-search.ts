import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { form, FormField } from '@angular/forms/signals';
import { ActivatedRoute, ParamMap, Router } from '@angular/router';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { combineLatest, map, merge, of, startWith, Subject, switchMap, tap } from 'rxjs';
import { SearchField, SearchFrom, VideoSortOption } from '../../../core/graphql/generated/graphql';
import { GqlService } from '../../../services/GQL-service/GQL.service';
import { maxLengthRule } from '../../../services/validation-service/validation.rules';
import { VideoUpdateEventService } from '../../../services/video-update-event-service/video-update-event.service';
import { Pagination } from '../../../shared/components/pagination/pagination';
import { TagChipInput } from '../../../shared/components/tag-chip-input/tag-chip-input';
import { VideoCard } from '../../../shared/components/video-card/video-card';
import { ResultState, SearchVideosDetail } from '../../../shared/models/GQL-result.model';
import { VideoFilters } from '../../../shared/models/search.model';
import { leavePagePastEnd, pageIn, sortIn, totalPagesOf } from '../../../shared/paged-list';
import { environment } from '../../../../environments/environment';
import { SearchModeSelect } from '../search-mode-select/search-mode-select';
import { BarMenu } from '../bar-menu/bar-menu';

type TextFilters = Omit<VideoFilters, 'tags'>;

interface VideoSearchCriteria extends VideoFilters {
  sortBy: VideoSortOption;
}

const SORT_OPTIONS = [
  { value: VideoSortOption.LastUpdate, label: 'Last Updated' },
  { value: VideoSortOption.MostLoved, label: 'Most Loved' },
  { value: VideoSortOption.MostViewed, label: 'Most Viewed' },
  { value: VideoSortOption.Longest, label: 'Longest' },
];

const URL_PARAMS = ['tag', 'author', 'title', 'sort', 'page'];

/** What the URL searches for. Any parameter counts as a search: without one nobody searched yet. */
function searchIn(params: ParamMap): VideoSearchCriteria & { page: number; searched: boolean } {
  return {
    tags: params.getAll('tag'),
    author: params.get('author') ?? '',
    title: params.get('title') ?? '',
    sortBy: sortIn(params, SORT_OPTIONS),
    page: pageIn(params),
    searched: URL_PARAMS.some(param => params.has(param)),
  };
}

/**
 * Searches videos by tags first, then author and title.
 *
 * The URL is the only place a search is kept: searching means navigating, and the results
 * follow the URL. A refresh, a link and the back button need nothing more.
 */
@Component({
  selector: 'app-video-search',
  imports: [
    FormField,
    MatAutocompleteModule,
    MatIconModule,
    MatProgressSpinnerModule,
    Pagination,
    SearchModeSelect,
    BarMenu,
    TagChipInput,
    VideoCard,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './video-search.html',
})
export class VideoSearch {
  private gqlService = inject(GqlService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private events = inject(VideoUpdateEventService);

  readonly sortOptions = SORT_OPTIONS;
  readonly skeletonCards = Array.from({ length: 15 }, (_, i) => i);

  private search$ = this.route.queryParamMap.pipe(map(searchIn));
  search = toSignal(this.search$, { requireSync: true });
  // Another page or sort does not change what matches, so it must not look like a new value.
  filters = computed<VideoFilters>(
    () => ({ tags: this.search().tags, author: this.search().author, title: this.search().title }),
    { equal: (a, b) => JSON.stringify(a) === JSON.stringify(b) },
  );

  private searchedText = computed<TextFilters>(() => ({ author: this.search().author, title: this.search().title }));

  /*
    The text being typed, which searches nothing by itself. A field is reset only when what
    the URL searches for in it changes, so turning the page or searching with the other
    field does not wipe text that was not searched yet.
  */
  protected draft = linkedSignal<TextFilters, TextFilters>({
    source: this.searchedText,
    computation: (searched, previous) => ({
      author: previous?.source.author === searched.author ? previous.value.author : searched.author,
      title: previous?.source.title === searched.title ? previous.value.title : searched.title,
    }),
  });

  searchForm = form(this.draft, path => {
    maxLengthRule(path.author, environment.VALIDATION_RULES.NAME_MAX_LENGTH);
    maxLengthRule(path.title, environment.VALIDATION_RULES.NAME_MAX_LENGTH);
  });

  readonly textFilters = [
    {
      key: 'author',
      label: 'Author',
      labelClass: 'text-green-600 bg-green-100 dark:bg-green-500/20',
      suggestions: this.suggestionsFor('author', SearchField.Author),
    },
    {
      key: 'title',
      label: 'Title',
      labelClass: 'text-orange-500 bg-orange-100 dark:bg-orange-500/20',
      suggestions: this.suggestionsFor('title', SearchField.Name),
    },
  ] as const;

  private retry = new Subject<void>();

  /*
    Any change, not just one to a video on screen: what matches is what changes. A video
    tagged elsewhere is not in the results yet; a deletion shifts every page.
  */
  results = toSignal<ResultState<SearchVideosDetail | null>, ResultState<SearchVideosDetail | null>>(
    combineLatest([this.search$, merge(this.events.onEvent(), this.retry).pipe(startWith(null))]).pipe(
      switchMap(([search]) => search.searched
        ? this.gqlService.searchVideosQuery(
            SearchFrom.SearchPage, search.sortBy, search.author || undefined, search.title || undefined, search.page, search.tags,
          ).pipe(tap(result => leavePagePastEnd(this.router, this.route, search.page, result)))
        : of(this.gqlService.initialSignalData<SearchVideosDetail | null>(null))),
    ),
    { initialValue: this.gqlService.initialSignalData<SearchVideosDetail | null>(null) },
  );

  videos = computed(() => this.results().data?.videos ?? []);
  totalPages = computed(() => totalPagesOf(this.results().data));

  private suggestionsFor(field: keyof TextFilters, type: SearchField) {
    return toSignal(
      this.gqlService.getSuggestionsQuery(toObservable(computed(() => this.draft()[field])), type),
      { initialValue: this.gqlService.initialSignalData<string[]>([]) },
    );
  }

  onSearch() {
    if (this.searchForm().invalid()) return;
    this.searchFor({});
  }

  onTagsChange(tags: string[]) {
    this.searchFor({ tags });
  }

  onSuggestionPicked(field: keyof TextFilters, value: string) {
    this.setText(field, value);
    this.searchFor({});
  }

  onSortChange(sortBy: VideoSortOption) {
    const { author, title, page } = this.search();
    const text = this.validText();
    // A sort alone never changes how many match; changed text does.
    const sameMatches = text.author === author && text.title === title;
    this.searchFor({ sortBy }, sameMatches ? page : 1);
  }

  onPageChange(page: number) {
    void this.router.navigate([], { relativeTo: this.route, queryParams: { page }, queryParamsHandling: 'merge' });
  }

  setText(field: keyof TextFilters, value: string) {
    this.draft.update(draft => ({ ...draft, [field]: value }));
  }

  /** The typed text, except that a field too long to search with keeps what it searched for last. */
  private validText(): TextFilters {
    const { author, title } = this.search();
    const draft = this.draft();
    return {
      author: this.searchForm.author().invalid() ? author : draft.author.trim(),
      title: this.searchForm.title().invalid() ? title : draft.title.trim(),
    };
  }

  /** Searches with the change given, and with whatever text was typed but not searched yet. */
  private searchFor(change: Partial<VideoSearchCriteria>, page = 1) {
    const { tags, author, title, sortBy } = { ...this.search(), ...this.validText(), ...change };
    const target = this.router.createUrlTree([], {
      relativeTo: this.route,
      queryParams: { tag: tags, author: author || null, title: title || null, sort: sortBy, page },
    });
    // The router ignores a navigation to where it is, yet asking again may follow a failure.
    if (this.router.serializeUrl(target) === this.router.url) this.retry.next();
    else void this.router.navigateByUrl(target);
  }
}
