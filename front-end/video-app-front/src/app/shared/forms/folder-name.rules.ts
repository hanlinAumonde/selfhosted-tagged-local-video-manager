import { maxLengthError, requiredError, SchemaPath, validate } from '@angular/forms/signals';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';

/** Characters that would make a folder name address something other than one child. */
const FOLDER_NAME_SEPARATORS = ['/', '\\'];

/** Mirrors SYSTEM_DIRECTORY_NAMES in the backend's constants; compared in lower case. */
const SYSTEM_FOLDER_NAMES = [
  'system volume information',
  '$recycle.bin',
  'recycler',
  'lost+found',
  '@eadir',
  '#recycle',
  '.git',
  '.trash',
];

/**
 * Mirrors the rules the backend enforces on a new folder name, so the dialog can say
 * what is wrong before a round-trip. The backend still rejects the same names — this
 * one is for the message, that one is for the guarantee.
 */
export function folderNameRule(path: SchemaPath<string>): void {
  validate(path, ({ value }) => {
    const trimmed = value().trim();
    if (!trimmed) {
      return requiredError({ message: 'A folder name is required' });
    }
    if (FOLDER_NAME_SEPARATORS.some(separator => trimmed.includes(separator))) {
      return { kind: 'folderSeparator', message: 'A folder name cannot contain "/" or "\\"' };
    }
    if (trimmed === '.' || trimmed === '..') {
      return { kind: 'folderRelativeReference', message: 'That is not a folder name' };
    }
    if (SYSTEM_FOLDER_NAMES.includes(trimmed.toLowerCase())) {
      return { kind: 'folderReserved', message: 'That name is reserved for the system' };
    }
    const max = VALIDATION_LIMITS.NAME_MAX_LENGTH;
    if (trimmed.length > max) {
      return maxLengthError(max, { message: `Maximum length is ${max} characters` });
    }
    return null;
  });
}
