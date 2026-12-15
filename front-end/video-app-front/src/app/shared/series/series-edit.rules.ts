import { disabled, hidden, schema } from '@angular/forms/signals';
import { VALIDATION_LIMITS } from '@core/constants/validation-limits';
import { maxLengthRule } from '@shared/forms/form.rules';
import { SeriesEdit } from './series-edit.model';

/**
 * Rules for the series half of an edit form, shared by the single-video and batch panels.
 *
 * `disabled` and `hidden` do the work that conditional rendering used to: a field that is
 * off does not validate and does not reach the parent's validity, so a stale name left over
 * from a cancelled edit cannot block a save that no longer touches the series.
 */
export const seriesEditSchema = schema<SeriesEdit>(path => {
  maxLengthRule(path.name, VALIDATION_LIMITS.SERIES_NAME_MAX_LENGTH);

  disabled(path.name, {
    when: ({ valueOf }) => !valueOf(path.modify) || valueOf(path.action) === 'clear',
  });

  // Clearing a series discards any ordering, so none is collected for it.
  hidden(path.members, {
    when: ({ valueOf }) => !valueOf(path.modify) || valueOf(path.action) === 'clear',
  });
});
