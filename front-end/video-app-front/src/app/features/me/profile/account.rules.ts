import { SchemaPath, validate } from '@angular/forms/signals';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';

/**
 * Mirrors the backend's username rules (AccountService): trimmed, 3 to 32 characters, no
 * whitespace inside. The backend still refuses the same names, and also a taken one.
 */
export function usernameRule(path: SchemaPath<string>): void {
  validate(path, ({ value }) => {
    const { USERNAME_MIN_LENGTH: min, USERNAME_MAX_LENGTH: max } = VALIDATION_LIMITS;
    const trimmed = value().trim();
    if (trimmed.length < min || trimmed.length > max) {
      return { kind: 'usernameLength', message: `Username must be ${min} to ${max} characters` };
    }
    if (/\s/.test(trimmed)) {
      return { kind: 'usernameWhitespace', message: 'Username must not contain spaces' };
    }
    return null;
  });
}

/** Mirrors the backend's password rule. Untrimmed: spaces are part of a password. */
export function newPasswordRule(path: SchemaPath<string>): void {
  validate(path, ({ value }) => {
    const { PASSWORD_MIN_LENGTH: min, PASSWORD_MAX_LENGTH: max } = VALIDATION_LIMITS;
    return value().length < min || value().length > max
      ? { kind: 'passwordLength', message: `Password must be ${min} to ${max} characters` }
      : null;
  });
}
