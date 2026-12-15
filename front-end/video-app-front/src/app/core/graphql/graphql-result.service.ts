import { inject, Injectable } from '@angular/core';
import { ObservableQuery } from '@apollo/client';
import { DeepPartial } from '@apollo/client/utilities';
import { Apollo } from 'apollo-angular';
import { catchError, map, Observable, of, tap } from 'rxjs';
import { ToastType } from '@core/toast/toast.model';
import { ToastService } from '@core/toast/toast.service';
import { authErrorCode } from './auth-error';
import { ResultState } from './result-state';

@Injectable({ providedIn: 'root' })
export class GraphqlResultService {
  private toastService = inject(ToastService);

  /**
   * Turns what Apollo emits into result states, reporting a failure in a toast unless told
   * not to. The stream never errors: a failed request is a result without data.
   */
  toResultState<TData, TResult>(
    gqlObservable: Observable<ObservableQuery.Result<TData, "empty" | "complete" | "streaming" | "partial"> | Apollo.MutateResult<TData>>,
    dataExtractor: (data: NonNullable<TData> | NonNullable<DeepPartial<TData>>) => TResult | null,
    isWatchQuery: boolean = true,
    toastErrors: boolean = true,
  ): Observable<ResultState<TResult>> {
    return gqlObservable.pipe(
        tap(result => {
          // The auth error link has already dealt with these: a redirect or its own toast.
          if (toastErrors && result.error && !authErrorCode(result.error)) this.reportError(result.error.message);
        }),
        map(result => ({
          loading: isWatchQuery? (result.loading ?? true) : false,
          error: result.error?.message ?? null,
          data: result.data ? dataExtractor(result.data) : null
        })),
        catchError((error) => {
          const message = error.message ?? 'An unknown error occurred';
          if (toastErrors) this.reportError(message);
          return of<ResultState<TResult>>({ loading: false, error: message, data: null });
        }),
      )
  }

  private reportError(message: string) {
    this.toastService.emitNewToast(`Failed GraphQL request: ${message}`, ToastType.Error);
  }
}
