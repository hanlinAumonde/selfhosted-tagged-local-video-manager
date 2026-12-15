import { Role } from '@core/graphql/generated/graphql';

export interface CurrentUser {
  id: string;
  username: string;
  role: Role;
}

/** How a tab learns that another tab of the app changed who is logged in. */
export type AuthChange = { type: 'logout' } | { type: 'login'; userId: string };

export type AuthOutcome = { ok: true } | { ok: false; message: string | null };