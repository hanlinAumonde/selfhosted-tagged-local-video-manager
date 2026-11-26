import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { request, type FullConfig } from '@playwright/test';

/*
  Logs in as the e2e admin through the API, once per run, and saves the session cookie
  as the storage state every journey starts from. The stack is same-origin behind nginx,
  so the cookie works exactly as a browser's would; no journey needs the login page.
*/

/** Where the logged-in admin's cookies are kept for the journeys (see playwright.config.ts). */
export const ADMIN_STORAGE_STATE = join(__dirname, '..', '.auth', 'admin.json');

const LOGIN = `
  mutation Login($username: String!, $password: String!, $rememberMe: Boolean!) {
    login(username: $username, password: $password, rememberMe: $rememberMe) { id }
  }
`;

/** The accounts init-admin created come from e2e.env, the same file the stack reads. */
function e2eEnv(): Record<string, string> {
  const lines = readFileSync(join(__dirname, '..', 'e2e.env'), 'utf-8').split(/\r?\n/);
  return Object.fromEntries(
    lines
      .filter(line => line.trim() && !line.trimStart().startsWith('#') && line.includes('='))
      .map(line => [line.slice(0, line.indexOf('=')).trim(), line.slice(line.indexOf('=') + 1).trim()]),
  );
}

export default async function globalSetup(config: FullConfig): Promise<void> {
  const baseURL = config.projects[0].use.baseURL;
  const env = e2eEnv();
  const api = await request.newContext({ baseURL });
  try {
    const response = await api.post('/graphql', {
      data: {
        query: LOGIN,
        variables: { username: env['ADMIN_USERNAME'], password: env['ADMIN_PASSWORD'], rememberMe: true },
      },
    });
    const body = await response.json();
    if (!response.ok() || body.errors) {
      throw new Error(`e2e admin login failed: ${response.status()} ${JSON.stringify(body.errors)}`);
    }
    await api.storageState({ path: ADMIN_STORAGE_STATE });
  } finally {
    await api.dispose();
  }
}
