import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { form, FormField, FormRoot, required, submit, validate } from '@angular/forms/signals';
import { MatButtonModule } from '@angular/material/button';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { AuthService } from '../../../services/auth-service/auth.service';
import { newPasswordRule, usernameRule } from '../../../services/validation-service/validation.rules';

/** What the last submission of one form came to; shown under it until the next one. */
type Outcome = { ok: true; message: string } | { ok: false; message: string | null } | null;

const EMPTY_PASSWORDS = { currentPassword: '', newPassword: '', confirmPassword: '' };

@Component({
  selector: 'app-profile',
  imports: [FormField, FormRoot, MatButtonModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './profile.html',
})
export class Profile {
  auth = inject(AuthService);

  private usernameModel = signal({ username: this.auth.currentUser()?.username ?? '' });
  usernameOutcome = signal<Outcome>(null);
  usernameForm = form(
    this.usernameModel,
    path => usernameRule(path.username),
    { submission: { action: () => this.saveUsername() } },
  );
  // The backend would accept it, but saving the name already held only looks like a change.
  unchangedUsername = computed(() => this.usernameModel().username.trim() === this.auth.currentUser()?.username);

  private passwordModel = signal({ ...EMPTY_PASSWORDS });
  passwordOutcome = signal<Outcome>(null);
  passwordForm = form(
    this.passwordModel,
    path => {
      required(path.currentPassword, { message: 'Enter your current password' });
      newPasswordRule(path.newPassword);
      validate(path.confirmPassword, ({ value, valueOf }) =>
        value() !== valueOf(path.newPassword) ? { kind: 'passwordMismatch', message: 'Passwords do not match' } : null,
      );
    },
    { submission: { action: () => this.savePassword() } },
  );

  submitUsername() {
    if (this.usernameForm().submitting() || this.unchangedUsername()) return;
    submit(this.usernameForm);
  }

  submitPassword() {
    if (this.passwordForm().submitting()) return;
    submit(this.passwordForm);
  }

  private async saveUsername(): Promise<null> {
    this.usernameOutcome.set(null);
    const outcome = await this.auth.changeUsername(this.usernameModel().username);
    if (outcome.ok) {
      // The backend trims; show the name as stored.
      this.usernameModel.set({ username: this.auth.currentUser()!.username });
      this.usernameOutcome.set({ ok: true, message: 'Username changed' });
    } else {
      this.usernameOutcome.set(outcome);
    }
    return null;
  }

  private async savePassword(): Promise<null> {
    this.passwordOutcome.set(null);
    const { currentPassword, newPassword } = this.passwordModel();
    const outcome = await this.auth.changePassword(currentPassword, newPassword);
    if (outcome.ok) {
      this.passwordForm().reset({ ...EMPTY_PASSWORDS });
      this.passwordOutcome.set({ ok: true, message: 'Password changed. Other devices have been logged out.' });
    } else {
      this.passwordOutcome.set(outcome);
    }
    return null;
  }
}
