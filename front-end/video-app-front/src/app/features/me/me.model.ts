import { LibraryListKind } from "@core/api/library/library-api.model";

export const TEXT: Record<LibraryListKind, { heading: string; empty: string }> = {
  loved: { heading: 'Loved videos', empty: 'You have not loved any video yet' },
  history: { heading: 'Watch history', empty: 'You have not watched any video yet' },
};

/** What the last submission of one form came to; shown under it until the next one. */
export type Outcome = { ok: true; message: string } | { ok: false; message: string | null } | null;

export const EMPTY_PASSWORDS = { currentPassword: '', newPassword: '', confirmPassword: '' };