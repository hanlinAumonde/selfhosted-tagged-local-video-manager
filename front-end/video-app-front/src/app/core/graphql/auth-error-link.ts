import { inject, Injector } from '@angular/core';
import { ApolloLink, CombinedGraphQLErrors } from '@apollo/client';
import { ErrorLink } from '@apollo/client/link/error';
import { AuthService } from '../../services/auth-service/auth.service';
import { ToastService } from '../../services/toast-service/toast.service';
import { ToastType } from '../../shared/models/toast.model';

/** The extensions.code values the backend gives a request it would not authorise. */
const AUTH_ERROR_CODES = ['UNAUTHENTICATED', 'FORBIDDEN', 'AUTH_UNAVAILABLE'] as const;
export type AuthErrorCode = (typeof AUTH_ERROR_CODES)[number];

const AUTH_ERROR_TOASTS: Record<Exclude<AuthErrorCode, 'UNAUTHENTICATED'>, string> = {
  FORBIDDEN: 'You are not allowed to do that.',
  AUTH_UNAVAILABLE: 'The login service is unavailable. Please try again later.',
};

/** The auth code a failed operation carries, if it failed for want of authorisation. */
export function authErrorCode(error: unknown): AuthErrorCode | null {
  if (!CombinedGraphQLErrors.is(error)) return null;
  for (const { extensions } of error.errors) {
    const code = extensions?.['code'];
    if (AUTH_ERROR_CODES.includes(code as AuthErrorCode)) return code as AuthErrorCode;
  }
  return null;
}

/*
  Here rather than in GqlService: GqlService turns a failed operation into a result without
  data, after which the cause can no longer be told apart. Call in an injection context.
*/
export function authErrorLink(): ApolloLink {
  // Resolved on first error, not now: AuthService needs Apollo, which is being built with this link.
  const injector = inject(Injector);
  return new ErrorLink(({ error }) => {
    const code = authErrorCode(error);
    if (code === 'UNAUTHENTICATED') {
      void injector.get(AuthService).redirectToLogin();
    } else if (code) {
      injector.get(ToastService).emitNewToast(AUTH_ERROR_TOASTS[code], ToastType.Error);
    }
  });
}
