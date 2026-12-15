import { Observable } from 'rxjs';

import { ResultState } from '@core/graphql/result-state';

/** Apollo hands results to subscribers asynchronously. Needs fake timers. */
export const tick = () => vi.advanceTimersByTimeAsync(0);

/** Everything a stream emits, and whether it has completed. */
export function record<T>(stream: Observable<ResultState<T>>) {
  const recorded = { results: [] as ResultState<T>[], completed: false, errored: false };
  stream.subscribe({
    next: result => recorded.results.push(result),
    complete: () => (recorded.completed = true),
    error: () => (recorded.errored = true),
  });
  return recorded;
}
