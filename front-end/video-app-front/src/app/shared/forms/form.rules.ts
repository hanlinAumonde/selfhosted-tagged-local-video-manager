import { maxLengthError, SchemaPath, validate } from '@angular/forms/signals';

/**
 * Caps a text field's length, reporting the limit in the message so templates need not build it.
 *
 * The built-in `maxLength` measures the raw value; this one measures the trimmed value.
 * Surrounding whitespace is therefore free, and a value that is only over the limit because
 * of padding stays valid.
 */
export function maxLengthRule(path: SchemaPath<string>, max: number): void {
  validate(path, ({ value }) => {
    const trimmed = value().trim();
    return trimmed.length > max
      ? maxLengthError(max, { message: `Maximum length is ${max} characters` })
      : null;
  });
}
