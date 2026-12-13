import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal } from '@angular/core';
import { toObservable, toSignal } from '@angular/core/rxjs-interop';
import { form, FormField } from '@angular/forms/signals';
import { ActivatedRoute, ParamMap, Router, RouterLink } from '@angular/router';
import { MatAutocompleteModule } from '@angular/material/autocomplete';
import { MatIconModule } from '@angular/material/icon';
import { combineLatest, map, merge, of, startWith, Subject, switchMap, tap } from 'rxjs';
import { AuthorSortOption, SearchField } from '../../../core/graphql/generated/graphql';
import { GqlService } from '../../../services/GQL-service/GQL.service';
import { maxLengthRule } from '../../../services/validation-service/validation.rules';
import { VideoUpdateEventService } from '../../../services/video-update-event-service/video-update-event.service';
import { Pagination } from '../../../shared/components/pagination/pagination';
import { UNKNOWN_AUTHOR } from '../../../shared/models/author.model';
import { AuthorSearchDetail, ResultState } from '../../../shared/models/GQL-result.model';
import { leavePagePastEnd, pageIn, sortIn, totalPagesOf } from '../../../shared/paged-list';
import { environment } from '../../../../environments/environment';
import { SearchModeSelect } from '../search-mode-select/search-mode-select';
import { BarMenu } from '../bar-menu/bar-menu';

const SORT_OPTIONS = [
  { value: AuthorSortOption.LastUpdate, label: 'Last Updated' },
  { value: AuthorSortOption.Name, label: 'Name' },
];

/** What the URL searches for; nothing is searched without a name. */
function searchIn(params: ParamMap) {
  return {
    name: (params.get('name') ?? '').trim(),
    sortBy: sortIn(params, SORT_OPTIONS),
    page: pageIn(params),
  };
}

/** Finds authors by name. As in the video search, the URL is the only place a search is kept. */
@Component({
  selector: 'app-author-search',
  imports: [FormField, MatAutocompleteModule, MatIconModule, Pagination, RouterLink, SearchModeSelect, BarMenu],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './author-search.html',
})
export class AuthorSearch {
  private gqlService = inject(GqlService);
  private route = inject(ActivatedRoute);
  private router = inject(Router);
  private events = inject(VideoUpdateEventService);

  readonly sortOptions = SORT_OPTIONS;
  readonly authorPage = environment.authorpage_api;

  private search$ = this.route.queryParamMap.pipe(map(searchIn));
  search = toSignal(this.search$, { requireSync: true });

  // Computed on its own, so that another page or sort does not reset what is being typed.
  private searchedName = computed(() => this.search().name);
  protected draft = linkedSignal(() => ({ name: this.searchedName() }));

  searchForm = form(this.draft, path => maxLengthRule(path.name, environment.VALIDATION_RULES.NAME_MAX_LENGTH));
  canSearch = computed(() => this.searchForm().valid() && this.draft().name.trim() !== '');

  private suggestions = toSignal(
    this.gqlService.getSuggestionsQuery(toObservable(computed(() => this.draft().name)), SearchField.Author),
    { initialValue: this.gqlService.initialSignalData<string[]>([]) },
  );
  // Unknown is suggested where it filters videos; here it would find nobody.
  suggestedAuthors = computed(() => (this.suggestions().data ?? []).filter(name => name !== UNKNOWN_AUTHOR));

  private retry = new Subject<void>();

  /** Asked for again on any change of a video: it may move to another author, or be the last of one. */
  results = toSignal<ResultState<AuthorSearchDetail | null>, ResultState<AuthorSearchDetail | null>>(
    combineLatest([this.search$, merge(this.events.onEvent(), this.retry).pipe(startWith(null))]).pipe(
      switchMap(([{ name, sortBy, page }]) => name
        ? this.gqlService.searchAuthorsQuery(name, sortBy, page).pipe(
            tap(result => leavePagePastEnd(this.router, this.route, page, result)),
          )
        : of(this.gqlService.initialSignalData<AuthorSearchDetail | null>(null))),
    ),
    { initialValue: this.gqlService.initialSignalData<AuthorSearchDetail | null>(null) },
  );

  authors = computed(() => this.results().data?.authors ?? []);
  totalPages = computed(() => totalPagesOf(this.results().data));

  onSearch() {
    if (this.canSearch()) this.searchFor(this.draft().name.trim(), this.search().sortBy, 1);
  }

  onSuggestionPicked(name: string) {
    this.draft.set({ name });
    this.onSearch();
  }

  onSortChange(sortBy: AuthorSortOption) {
    const searched = this.search();
    const name = this.canSearch() ? this.draft().name.trim() : searched.name;
    this.searchFor(name, sortBy, name === searched.name ? searched.page : 1);
  }

  onPageChange(page: number) {
    void this.router.navigate([], { relativeTo: this.route, queryParams: { page }, queryParamsHandling: 'merge' });
  }

  clear() {
    this.draft.set({ name: '' });
  }

  private searchFor(name: string, sort: AuthorSortOption, page: number) {
    const target = this.router.createUrlTree([], { relativeTo: this.route, queryParams: { name: name || null, sort, page } });
    // The router ignores a navigation to where it is, yet asking again may follow a failure.
    if (this.router.serializeUrl(target) === this.router.url) this.retry.next();
    else void this.router.navigateByUrl(target);
  }
}
