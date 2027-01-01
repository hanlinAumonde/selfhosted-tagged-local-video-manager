import { ChangeDetectionStrategy, Component, computed, effect, inject, signal } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { form, FormField, FormRoot, required, submit } from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { AuthService } from '@core/auth/auth.service';
import { APP_PATHS } from '@core/constants/app-paths';

@Component({
  selector: 'app-login',
  imports: [
    FormField,
    FormRoot,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressBarModule,
  ],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './login.html',
})
export class Login {
  private auth = inject(AuthService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);

  private model = signal({ username: '', password: '', rememberMe: false });
  refusal = signal<string | null>(null);

  loginForm = form(
    this.model,
    path => {
      required(path.username, { message: 'Enter your username' });
      required(path.password, { message: 'Enter your password' });
    },
    { submission: { action: () => this.login() } },
  );

  /*
    The submission ends with the backend's answer, but the page stays up until the navigation
    that follows a login completes; the form must not come back to life in between.
  */
  protected busy = computed(() => this.loginForm().submitting() || this.auth.currentUser() !== null);

  constructor() {
    // Logged in here or in another tab of the app: either way, on to where the user was going.
    effect(() => {
      if (this.auth.currentUser()) void this.router.navigateByUrl(this.returnUrl());
    });
  }

  submitForm() {
    if (this.busy()) return;
    submit(this.loginForm);
  }

  private async login(): Promise<null> {
    const { username, password, rememberMe } = this.model();
    this.refusal.set(null);
    const outcome = await this.auth.login(username, password, rememberMe);
    if (!outcome.ok) this.refusal.set(outcome.message);
    return null;
  }

  /*
    Only a path inside the app: "//host/x" is a protocol-relative URL, which the router
    would treat as a path but which reads as a link elsewhere to anyone copying it.
  */
  private returnUrl(): string {
    const url = this.route.snapshot.queryParamMap.get('returnUrl');
    const insideApp = !!url && url.startsWith('/') && !url.startsWith('//') && !url.startsWith('/\\');
    return insideApp ? url : APP_PATHS.home;
  }
}
