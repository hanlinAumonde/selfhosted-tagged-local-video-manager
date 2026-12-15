import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth.service';
import { APP_PATHS } from '@core/constants/app-paths';

/*
  The current user is known before the first navigation (AuthService.load runs as an app
  initializer), so both guards decide synchronously.
*/
export const authGuard: CanActivateFn = (route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.currentUser()) {
    return router.createUrlTree([APP_PATHS.login], { queryParams: { returnUrl: state.url } });
  }
  if (route.data['adminOnly'] && !auth.isAdmin()) {
    return router.parseUrl(APP_PATHS.home);
  }
  return true;
};

export const guestGuard: CanActivateFn = () =>
  inject(AuthService).currentUser() ? inject(Router).parseUrl(APP_PATHS.home) : true;
