import { computed, inject, Injectable, InjectionToken, OnDestroy, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Apollo } from 'apollo-angular';
import { firstValueFrom } from 'rxjs';
import {
  ChangePasswordGQL,
  ChangeUsernameGQL,
  LoginGQL,
  LogoutGQL,
  MeGQL,
  Role,
} from '../../core/graphql/generated/graphql';
import { GRAPHQL_WS_CLIENT } from '../../core/graphql/ws-client';
import { PageStateService } from '../Page-state-service/page-state.service';
import { ToastService } from '../toast-service/toast.service';
import { environment } from '../../../environments/environment';

export interface CurrentUser {
  id: string;
  username: string;
  role: Role;
}

/** How a tab learns that another tab of the app changed who is logged in. */
type AuthChange = { type: 'logout' } | { type: 'login'; userId: string };

/** A token so that a spec can see a reload asked for without the test page reloading. */
export const PAGE_RELOAD = new InjectionToken<() => void>('PAGE_RELOAD', {
  providedIn: 'root',
  factory: () => () => location.reload(),
});

export type AuthOutcome = { ok: true } | { ok: false; message: string | null };

@Injectable({ providedIn: 'root' })
export class AuthService implements OnDestroy {
  private meGQL = inject(MeGQL);
  private loginGQL = inject(LoginGQL);
  private logoutGQL = inject(LogoutGQL);
  private changeUsernameGQL = inject(ChangeUsernameGQL);
  private changePasswordGQL = inject(ChangePasswordGQL);
  private apollo = inject(Apollo);
  private wsClient = inject(GRAPHQL_WS_CLIENT);
  private router = inject(Router);
  private pageState = inject(PageStateService);
  private toasts = inject(ToastService);
  private reload = inject(PAGE_RELOAD);

  /*
    Tabs of the app share the session cookie, so a logout or login in one changes who the
    others are. Without telling them, a tab only finds out on its next request, and a
    playing video never does: the browser fetches the stream itself.
  */
  private channel = new BroadcastChannel(environment.authChannel);

  private _currentUser = signal<CurrentUser | null>(null);
  readonly currentUser = this._currentUser.asReadonly();
  readonly isAdmin = computed(() => this._currentUser()?.role === Role.Admin);

  private redirect: Promise<void> | null = null;

  constructor() {
    this.channel.onmessage = (e: MessageEvent<AuthChange>) => void this.onOtherTab(e.data);
  }

  ngOnDestroy(): void {
    this.channel.close();
  }

  /**
   * Learns who is logged in; runs before the first navigation so guards can read it.
   * Never rejects: an app that cannot tell starts as logged out.
   */
  async load(): Promise<void> {
    const result = await firstValueFrom(this.meGQL.fetch(), { defaultValue: null });
    this._currentUser.set(this.toCurrentUser(result?.data?.me));
  }

  async login(username: string, password: string, rememberMe: boolean): Promise<AuthOutcome> {
    const result = await firstValueFrom(
      this.loginGQL.mutate({ variables: { username, password, rememberMe } }),
      { defaultValue: null },
    );
    const user = this.toCurrentUser(result?.data?.login);
    if (!user) {
      return { ok: false, message: result?.error?.message ?? null };
    }
    await this.forgetPreviousIdentity();
    this._currentUser.set(user);
    this.tellOtherTabs({ type: 'login', userId: user.id });
    return { ok: true };
  }

  /** Ends the session and leaves for the login page, whatever the backend answered. */
  async logout(): Promise<void> {
    await firstValueFrom(this.logoutGQL.mutate(), { defaultValue: null });
    this.tellOtherTabs({ type: 'logout' });
    this._currentUser.set(null);
    await this.router.navigateByUrl(environment.loginpage_api);
    // After the navigation: pages leaving may still save their state on the way out.
    this.pageState.clearAllTabStates();
    await this.forgetPreviousIdentity();
  }

  /**
   * For a failure that cannot say why, such as a video element refused its stream: asks the
   * backend whether the session still exists, and leaves for the login page if not.
   */
  async verifySession(): Promise<void> {
    const result = await firstValueFrom(this.meGQL.fetch(), { defaultValue: null });
    // A failed check proves nothing; only a definite "nobody" does.
    if (result && !result.error && !result.data?.me) {
      await this.redirectToLogin();
    }
  }

  /** The session is gone: go to the login page, to come back to where the user was. */
  redirectToLogin(): Promise<void> {
    this._currentUser.set(null);
    if (this.redirect) return this.redirect;
    if (this.router.url.split('?')[0] === environment.loginpage_api) return Promise.resolve();

    const navigation = this.router.navigateByUrl(this.router.createUrlTree([environment.loginpage_api], {
      queryParams: { returnUrl: this.router.url },
    }));
    this.redirect = this.toasts.muteErrorsUntil(navigation).finally(() => (this.redirect = null));
    return this.redirect;
  }

  private async onOtherTab(change: AuthChange) {
    const current = this._currentUser();
    if (change.type === 'logout') {
      if (!current) return;
      // The session is already gone; only this tab's own traces remain to clear.
      await this.redirectToLogin();
      this.pageState.clearAllTabStates();
      await this.forgetPreviousIdentity();
    } else if (!current) {
      await this.load();
    } else if (current.id !== change.userId) {
      // Someone else now owns the cookie: rebuilding every view by hand is more to get
      // wrong than a reload, which also reruns the guards for the new role.
      this.reload();
    }
  }

  private tellOtherTabs(change: AuthChange) {
    this.channel.postMessage(change);
  }

  /*
    Whoever comes next must not see the cached data of the one before (loved marks, admin
    lists), and the socket must handshake again to carry the new cookie.
  */
  private async forgetPreviousIdentity() {
    await this.apollo.client.clearStore();
    this.wsClient.terminate();
  }

  /** Renames the current user; the name shown everywhere becomes the one the backend stored. */
  async changeUsername(username: string): Promise<AuthOutcome> {
    const result = await firstValueFrom(
      this.changeUsernameGQL.mutate({ variables: { username } }),
      { defaultValue: null },
    );
    const user = this.toCurrentUser(result?.data?.changeUsername);
    if (!user) return { ok: false, message: result?.error?.message ?? null };
    this._currentUser.set(user);
    return { ok: true };
  }

  /** The backend also ends every other session of this user; this one stays logged in. */
  async changePassword(currentPassword: string, newPassword: string): Promise<AuthOutcome> {
    const result = await firstValueFrom(
      this.changePasswordGQL.mutate({ variables: { currentPassword, newPassword } }),
      { defaultValue: null },
    );
    return result?.data?.changePassword ? { ok: true } : { ok: false, message: result?.error?.message ?? null };
  }

  private toCurrentUser(user: { id: string; username: string; role: Role } | null | undefined): CurrentUser | null {
    return user ? { id: user.id, username: user.username, role: user.role } : null;
  }
}
