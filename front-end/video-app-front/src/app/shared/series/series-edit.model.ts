export interface BatchPanelVideoItem {
  id: string;
  name: string;
  seriesName?: string | null;
  seriesOrder?: number | null;
  /** File size in bytes; only the file browser's selection fills it, for the migration panel. */
  size?: number;
}

export type SeriesAction = 'set' | 'clear';

/**
 * The series half of an edit form, shared by the single-video and batch panels.
 *
 * `members` carries the ordering the user drags into place. Where that list comes from
 * differs per panel — fetched for one video, the current selection for a batch — so only
 * the shape and the rules are shared.
 */
export interface SeriesEdit {
  modify: boolean;
  action: SeriesAction;
  name: string;
  members: BatchPanelVideoItem[];
}
