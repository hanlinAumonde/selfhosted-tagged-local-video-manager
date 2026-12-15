import { MonoTypeOperatorFunction, pipe } from 'rxjs';
import { filter } from 'rxjs/operators';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';
import { SearchField } from '@core/graphql/generated/graphql';

/** Holds back typed text too long for its field: it cannot match, so it is not worth a request. */
export function filterValidInput(field: SearchField): MonoTypeOperatorFunction<string | null> {
  return pipe(
    filter((value: string | null) => {
      if (!value) return true;
      let maxLength = 0;
      switch (field) {
        case SearchField.Name:
          maxLength = VALIDATION_LIMITS.NAME_MAX_LENGTH;
          break;
        case SearchField.Author:
          maxLength = VALIDATION_LIMITS.AUTHOR_MAX_LENGTH;
          break;
        case SearchField.Tag:
          maxLength = VALIDATION_LIMITS.TAG_MAX_LENGTH;
          break;
        default:
          return false;
      }
      return value.trim().length <= maxLength;
    })
  );
}
