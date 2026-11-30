import { TestBed, ComponentFixture } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { TestbedHarnessEnvironment } from '@angular/cdk/testing/testbed';
import { MatButtonHarness } from '@angular/material/button/testing';
import { ApolloTestingController, ApolloTestingModule } from 'apollo-angular/testing';

import { Profile } from './profile';
import { AuthService } from '../../../services/auth-service/auth.service';
import { ChangePasswordDocument, ChangeUsernameDocument } from '../../../core/graphql/generated/graphql';
import { apolloAsInTheApp } from '../../../../testing/apollo-testing';
import { anAdmin, logInAs } from '../../../../testing/auth-testing';

const tick = () => new Promise<void>(resolve => setTimeout(resolve));

describe('Profile', () => {
  let fixture: ComponentFixture<Profile>;
  let apollo: ApolloTestingController;

  beforeEach(async () => {
    TestBed.configureTestingModule({
      imports: [ApolloTestingModule],
      providers: [provideRouter([])],
    });
    apollo = apolloAsInTheApp();
    await logInAs(anAdmin('alice'));
    fixture = TestBed.createComponent(Profile);
    await settle();
  });

  afterEach(() => apollo.verify());

  async function settle() {
    await tick();
    await fixture.whenStable();
  }

  type Section = 'Username' | 'Password';
  const element = () => fixture.nativeElement as HTMLElement;
  const section = (name: Section) => element().querySelector(`section[aria-label="${name}"]`)!;
  const input = (id: string) => element().querySelector<HTMLInputElement>(`#profile-${id}`)!;
  const button = (text: string) =>
    TestbedHarnessEnvironment.loader(fixture).getHarness(MatButtonHarness.with({ text }));
  const said = (name: Section, role: 'alert' | 'status') =>
    section(name).querySelector(`[role="${role}"]`)?.textContent!.trim() ?? null;
  const errorsIn = (name: Section) =>
    [...section(name).querySelectorAll('mat-error')].map(e => e.textContent!.trim());

  async function type(id: string, value: string) {
    input(id).value = value;
    input(id).dispatchEvent(new Event('input'));
    input(id).dispatchEvent(new Event('blur'));
    await settle();
  }

  async function fillPasswords(current: string, next: string, confirm = next) {
    await type('current-password', current);
    await type('new-password', next);
    await type('confirm-password', confirm);
  }

  describe('username', () => {
    it('shows the current username, ready to edit', () => {
      /*
        Given "alice" is logged in
        Then the page shows "alice"
        And the username field holds "alice"
      */
      expect(section('Username').textContent).toContain('alice');
      expect(input('username').value).toBe('alice');
    });

    it('renames the user and says so', async () => {
      /*
        Given "alice" is logged in
        When she enters "alicia" and saves
        Then changeUsername is sent with "alicia"
        And when it succeeds the current user is "alicia" and the page says the username was changed
      */
      await type('username', 'alicia');
      await (await button('Save username')).click();
      await settle();
      const op = apollo.expectOne(ChangeUsernameDocument);
      expect(op.operation.variables).toEqual({ username: 'alicia' });
      op.flushData({ changeUsername: anAdmin('alicia') });
      await settle();

      expect(TestBed.inject(AuthService).currentUser()?.username).toBe('alicia');
      expect(said('Username', 'status')).toBe('Username changed');
    });

    it('says why a rename was refused', async () => {
      /*
        Given "alice" is logged in
        When she saves "bob" and the backend answers "Username is already taken"
        Then the page shows "Username is already taken"
        And she is still "alice"
      */
      await type('username', 'bob');
      await (await button('Save username')).click();
      await settle();
      apollo.expectOne(ChangeUsernameDocument).flush({ data: null, errors: [{ message: 'Username is already taken' }] });
      await settle();

      expect(said('Username', 'alert')).toBe('Username is already taken');
      expect(TestBed.inject(AuthService).currentUser()?.username).toBe('alice');
    });

    it.each([
      ['al', 'Username must be 3 to 32 characters'],
      ['a'.repeat(33), 'Username must be 3 to 32 characters'],
      ['al ice', 'Username must not contain spaces'],
    ])('does not send "%s", saying why', async (name, message) => {
      /*
        Given "alice" is logged in
        When she enters a username the backend would refuse (too short, too long, with a space)
        Then the page says why
        And "Save username" is disabled, so nothing is sent
      */
      await type('username', name);

      expect(errorsIn('Username')).toEqual([message]);
      expect(await (await button('Save username')).isDisabled()).toBe(true);
    });

    it('does not send the name she already has', async () => {
      /*
        Given "alice" is logged in
        Then "Save username" is disabled while the field still holds "alice"
      */
      expect(await (await button('Save username')).isDisabled()).toBe(true);
    });
  });

  describe('password', () => {
    it('changes the password, clears the form and says other devices were logged out', async () => {
      /*
        Given "alice" is logged in
        When she enters her current password and a new one twice, and submits
        Then changePassword is sent with both
        And when it succeeds the fields are empty
        And the page says "Password changed. Other devices have been logged out."
      */
      await fillPasswords('old-secret', 'new-secret');
      await (await button('Change password')).click();
      await settle();
      const op = apollo.expectOne(ChangePasswordDocument);
      expect(op.operation.variables).toEqual({ currentPassword: 'old-secret', newPassword: 'new-secret' });
      op.flushData({ changePassword: true });
      await settle();

      expect([input('current-password').value, input('new-password').value, input('confirm-password').value])
        .toEqual(['', '', '']);
      expect(said('Password', 'status')).toBe('Password changed. Other devices have been logged out.');
    });

    it('says why a password change was refused and keeps what was typed', async () => {
      /*
        Given "alice" is logged in
        When she submits a wrong current password and the backend answers "Current password is incorrect"
        Then the page shows "Current password is incorrect"
        And the new password is still in its field
      */
      await fillPasswords('wrong', 'new-secret');
      await (await button('Change password')).click();
      await settle();
      apollo.expectOne(ChangePasswordDocument).flush({ data: null, errors: [{ message: 'Current password is incorrect' }] });
      await settle();

      expect(said('Password', 'alert')).toBe('Current password is incorrect');
      expect(input('new-password').value).toBe('new-secret');
    });

    it.each([
      ['a new password that does not match its confirmation', 'new-secret', 'new-secrex', 'Passwords do not match'],
      ['a new password shorter than 8 characters', 'short7c', 'short7c', 'Password must be 8 to 128 characters'],
    ])('does not send %s, saying why', async (_, next, confirm, message) => {
      /*
        Given "alice" is logged in
        When she enters her current password and a new one the backend would refuse, or a mistyped confirmation
        Then the page says why
        And "Change password" is disabled, so nothing is sent
      */
      await fillPasswords('old-secret', next, confirm);

      expect(errorsIn('Password')).toEqual([message]);
      expect(await (await button('Change password')).isDisabled()).toBe(true);
    });
  });
});
