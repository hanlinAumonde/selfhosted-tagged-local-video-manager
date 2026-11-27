import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth-service/auth.service';
import { environment } from '../../environments/environment';

/** Route data of a page only an admin may open. */
export const ADMIN_ONLY = { adminOnly: true };

/*
  The current user is known before the first navigation (AuthService.load runs as an app
  initializer), so both guards decide synchronously.
*/
export const authGuard: CanActivateFn = (route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.currentUser()) {
    return router.createUrlTree([environment.loginpage_api], { queryParams: { returnUrl: state.url } });
  }
  if (route.data['adminOnly'] && !auth.isAdmin()) {
    return router.parseUrl(environment.homepage_api);
  }
  return true;
};

export const guestGuard: CanActivateFn = () =>
  inject(AuthService).currentUser() ? inject(Router).parseUrl(environment.homepage_api) : true;
