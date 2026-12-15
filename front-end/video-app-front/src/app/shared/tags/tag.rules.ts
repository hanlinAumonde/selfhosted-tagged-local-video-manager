import { SchemaPath, validate } from '@angular/forms/signals';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';

export interface ValidationResult {
  valid: boolean;
  error?: string;
}

/** Caps how many tags a field may hold. This rule used to live outside the form, in a computed. */
export function tagListRule(path: SchemaPath<string[]>): void {
  validate(path, ({ value }) => {
    const max = VALIDATION_LIMITS.MAX_TAGS_COUNT;
    if (value().length > max) {
      return { kind: 'maxTags', message: `Maximum ${max} tags allowed` };
    }
    return null;
  });
}

export function validateTag(value: string | null | undefined): ValidationResult {
  if (!value) return { valid: true };
  const trimmed = value.trim();
  if (trimmed.length === 0) return { valid: true };
  if (trimmed.length > VALIDATION_LIMITS.TAG_MAX_LENGTH) {
    return { valid: false, error: `Tag maximum length is ${VALIDATION_LIMITS.TAG_MAX_LENGTH} characters` };
  }
  return { valid: true };
}

export function validateTagsArray(tags: string[]): ValidationResult {
  if (tags.length > VALIDATION_LIMITS.MAX_TAGS_COUNT) {
    return { valid: false, error: `Maximum ${VALIDATION_LIMITS.MAX_TAGS_COUNT} tags allowed` };
  }
  return { valid: true };
}
