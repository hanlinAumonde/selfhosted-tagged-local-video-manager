import { expect, test } from '@playwright/test';
import { ADMIN_STORAGE_STATE, USER_STORAGE_STATE } from '../support/global-setup';
import { content, openDirectory } from '../support/file-browser';

/*
  What an ordinary user (test_user, created by the e2e init-admin) may see. Logged in
  through the API by global-setup.ts. Uses only the seeded "permissions" directory of
  Local-resource/Resource-1.
*/

test.use({ storageState: USER_STORAGE_STATE });

test('an ordinary user sees only the pages anyone may open', async ({ page }) => {
  /*
    Given test_user is logged in
    When they open the home page
    Then the sidebar shows HomePage and Search
    And it does not show File Browser or Management
  */
  await page.goto('/home');

  const links = page.locator('app-sidebar nav a');
  await expect(links).toHaveCount(2);
  expect(await links.evaluateAll(as => as.map(a => a.getAttribute('href')))).toEqual(['/home', '/search']);
});

test('an ordinary user who types an admin page address lands on the home page', async ({ page }) => {
  /*
    Given test_user is logged in
    When they open "/file-browser"
    Then they are on the home page
    When they open "/management"
    Then they are on the home page
  */
  await page.goto('/file-browser');
  await expect(page).toHaveURL(/\/home$/);

  await page.goto('/management');
  await expect(page).toHaveURL(/\/home$/);
});

test('an ordinary user can play and love a video but not edit it', async ({ page, context, browser }) => {
  /*
    Given test_user is logged in
    When they open the player of a seeded video
    Then the video is shown
    And there is no edit button, and the loved button can be clicked
  */
  // Videos enter the library when an admin first browses their directory.
  const admin = await browser.newContext({ storageState: ADMIN_STORAGE_STATE });
  const adminPage = await admin.newPage();
  await openDirectory(adminPage, 'Local-resource', 'Resource-1', 'permissions');
  await expect(content(adminPage).getByText('viewing', { exact: true })).toBeVisible();
  await admin.close();

  await page.goto('/search');
  await content(page).locator('input[type="text"]').first().fill('viewing');
  await content(page).locator('button:has(> mat-icon[fonticon="search"])').click();
  const results = content(page).locator('app-video-card p.font-semibold');
  await expect(results).toHaveText(['viewing']);

  const [player] = await Promise.all([context.waitForEvent('page'), results.first().click()]);
  await expect(player.getByRole('heading', { name: 'viewing', exact: true })).toBeVisible();
  await expect(player.locator('#love-icon')).toBeEnabled();
  await expect(player.locator('mat-icon[fonticon="build"]')).toHaveCount(0);
});
