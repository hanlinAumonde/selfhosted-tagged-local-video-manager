import { expect, Page, test } from '@playwright/test';
import { e2eEnv } from '../support/global-setup';

/*
  Logging in through the login page, as a person does, rather than through the API the
  other journeys use. Starts from a context without cookies. Every login here starts a
  session of its own, so logging out does not end the one the other journeys run on.
*/

test.use({ storageState: { cookies: [], origins: [] } });

const env = e2eEnv();
const SESSION_COOKIE = 'video_app_session';

async function logIn(page: Page, password: string, rememberMe = false) {
  await page.getByLabel('Username').fill(env['ADMIN_USERNAME']);
  await page.getByLabel('Password').fill(password);
  if (rememberMe) await page.getByLabel('Remember me').check();
  await page.getByRole('button', { name: 'Log in' }).click();
}

/** Logging out lives at the bottom of the user's own page. */
async function logOut(page: Page) {
  await page.goto('/me');
  await page.getByRole('button', { name: 'Log out' }).click();
}

test('a visitor is sent to log in and comes back to the page they asked for', async ({ page }) => {
  /*
    Given nobody is logged in
    When the visitor opens "/search"
    Then the login page is shown, without the sidebar
    When they log in as the e2e admin without remember-me
    Then they are on the search page
    And the header shows the admin's username
  */
  await page.goto('/search');

  await expect(page).toHaveURL(/\/login\?returnUrl=%2Fsearch%2Fvideos$/);
  await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible();
  await expect(page.locator('app-sidebar')).toHaveCount(0);

  await logIn(page, env['ADMIN_PASSWORD']);

  await expect(page).toHaveURL(/\/search\/videos$/);
  await expect(page.locator('app-header')).toContainText(env['ADMIN_USERNAME']);
});

test('a wrong password is refused on the page', async ({ page }) => {
  /*
    Given nobody is logged in and the login page is open
    When the visitor logs in as the e2e admin with a wrong password
    Then the page says "Invalid username or password"
    And they are still on the login page
  */
  await page.goto('/login');

  await logIn(page, 'not-the-password');

  await expect(page.getByRole('alert')).toHaveText('Invalid username or password');
  await expect(page).toHaveURL(/\/login$/);
});

test('remember-me keeps the session after the browser closes', async ({ page, context }) => {
  /*
    Given the visitor logs in as the e2e admin with remember-me checked
    Then the session cookie outlives the browser (it has an expiry)
    When they log in again without remember-me
    Then the session cookie ends with the browser (it has no expiry)
  */
  const sessionCookie = async () => (await context.cookies()).find(c => c.name === SESSION_COOKIE);

  await page.goto('/login');
  await logIn(page, env['ADMIN_PASSWORD'], true);
  await expect(page).toHaveURL(/\/home$/);
  expect((await sessionCookie())?.expires).toBeGreaterThan(Date.now() / 1000);

  await context.clearCookies();
  await page.goto('/login');
  await logIn(page, env['ADMIN_PASSWORD']);
  await expect(page).toHaveURL(/\/home$/);
  // Playwright reports a cookie without Max-Age / Expires as expiring at -1.
  expect((await sessionCookie())?.expires).toBe(-1);
});

test('logging out returns to the login page and keeps the user out', async ({ page }) => {
  /*
    Given the visitor has logged in as the e2e admin
    When they click "Log out" on their own page
    Then they are on the login page
    When they open "/home"
    Then they are sent back to the login page
  */
  await page.goto('/login');
  await logIn(page, env['ADMIN_PASSWORD']);
  await expect(page).toHaveURL(/\/home$/);

  await logOut(page);
  await expect(page).toHaveURL(/\/login$/);

  await page.goto('/home');
  await expect(page).toHaveURL(/\/login\?returnUrl=%2Fhome$/);
});

test('logging out in one tab sends the other tabs to the login page on their own', async ({ page, context }) => {
  /*
    Given the visitor has logged in as the e2e admin and has the search page open in a second tab
    When they log out in the first tab
    Then the second tab is on the login page without being touched, ready to return to the search page
    When they log in again in the first tab
    Then the second tab goes back to the search page on its own
  */
  await page.goto('/login');
  await logIn(page, env['ADMIN_PASSWORD']);
  await expect(page).toHaveURL(/\/home$/);
  const other = await context.newPage();
  await other.goto('/search');
  await expect(other.locator('app-sidebar')).toBeVisible();

  await logOut(page);

  await expect(other).toHaveURL(/\/login\?returnUrl=%2Fsearch%2Fvideos$/);

  await logIn(page, env['ADMIN_PASSWORD']);
  await expect(other).toHaveURL(/\/search\/videos$/);
});
