import { ActivatedRoute, ParamMap, Router } from '@angular/router';
import { environment } from '../../environments/environment';
import { ResultState } from './models/GQL-result.model';

interface PagedResult {
  pagination: { size: number; totalCount: number };
}

/**
 * The page the URL names; the first when it names none, or nonsense. The backend refuses pages
 * past its limit, so one is cut down to it, to land on the last page like any other past the end.
 */
export function pageIn(params: ParamMap): number {
  const page = Number(params.get('page'));
  return Number.isInteger(page) && page > 0 ? Math.min(page, environment.VALIDATION_RULES.PAGE_NUMBER_MAX) : 1;
}

/** The sort the URL names; the first on offer when it names none, or one not on offer. */
export function sortIn<T extends string>(params: ParamMap, options: readonly { value: T }[]): T {
  return (options.find(option => option.value === params.get('sort')) ?? options[0]).value;
}

/** How many pages the result spans; 0 before there is one. */
export function totalPagesOf(result: PagedResult | null): number {
  if (!result || result.pagination.size === 0) return 0;
  return Math.ceil(result.pagination.totalCount / result.pagination.size);
}

/**
 * Lands on the last page that holds something when `page` is past it: the list shrank under
 * the page on screen, or the URL is stale. Replaces the empty page in the history, which
 * would otherwise send the user straight back here each time they go back to it.
 */
export function leavePagePastEnd(
  router: Router, route: ActivatedRoute, page: number, result: ResultState<PagedResult | null>,
): void {
  if (result.loading || !result.data || result.data.pagination.size === 0) return;
  const lastPage = Math.max(1, totalPagesOf(result.data));
  if (page <= lastPage) return;
  void router.navigate([], {
    relativeTo: route, queryParams: { page: lastPage }, queryParamsHandling: 'merge', replaceUrl: true,
  });
}
