import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { request, type FullConfig } from '@playwright/test';

/*
  Logs in as the e2e admin and as test_user through the API, once per run, and saves each
  session cookie as a storage state: the admin's is the one every journey starts from. The
  stack is same-origin behind nginx, so the cookie works exactly as a browser's would; only
  the login journey goes through the login page.
*/

/** Where the logged-in admin's cookies are kept for the journeys (see playwright.config.ts). */
export const ADMIN_STORAGE_STATE = join(__dirname, '..', '.auth', 'admin.json');
/** test_user's cookies, for the journeys about what an ordinary user may do. */
export const USER_STORAGE_STATE = join(__dirname, '..', '.auth', 'user.json');

const LOGIN = `
  mutation Login($username: String!, $password: String!, $rememberMe: Boolean!) {
    login(username: $username, password: $password, rememberMe: $rememberMe) { id }
  }
`;

/** The accounts init-admin created come from e2e.env, the same file the stack reads. */
export function e2eEnv(): Record<string, string> {
  const lines = readFileSync(join(__dirname, '..', 'e2e.env'), 'utf-8').split(/\r?\n/);
  return Object.fromEntries(
    lines
      .filter(line => line.trim() && !line.trimStart().startsWith('#') && line.includes('='))
      .map(line => [line.slice(0, line.indexOf('=')).trim(), line.slice(line.indexOf('=') + 1).trim()]),
  );
}

async function saveSession(baseURL: string | undefined, username: string, password: string, path: string) {
  const api = await request.newContext({ baseURL });
  try {
    const response = await api.post('/graphql', {
      data: { query: LOGIN, variables: { username, password, rememberMe: true } },
    });
    const body = await response.json();
    if (!response.ok() || body.errors) {
      throw new Error(`e2e login as ${username} failed: ${response.status()} ${JSON.stringify(body.errors)}`);
    }
    await api.storageState({ path });
  } finally {
    await api.dispose();
  }
}

export default async function globalSetup(config: FullConfig): Promise<void> {
  const baseURL = config.projects[0].use.baseURL;
  const env = e2eEnv();
  await saveSession(baseURL, env['ADMIN_USERNAME'], env['ADMIN_PASSWORD'], ADMIN_STORAGE_STATE);
  await saveSession(baseURL, env['TEST_USER_USERNAME'], env['TEST_USER_PASSWORD'], USER_STORAGE_STATE);
}
