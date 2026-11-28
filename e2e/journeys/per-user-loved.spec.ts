import { BrowserContext, expect, Page, test } from '@playwright/test';
import { ADMIN_STORAGE_STATE, USER_STORAGE_STATE } from '../support/global-setup';
import { content, openDirectory } from '../support/file-browser';

/*
  A loved mark belongs to the user who set it; only the count is shared. The admin and
  test_user each get their own browser context. Uses only the seeded "per-user-loved"
  directory of Local-resource/Resource-1.
*/

/** Searches the video by title and opens its player, which the card opens in a new tab. */
async function openPlayer(context: BrowserContext, title: string): Promise<Page> {
  const page = await context.newPage();
  await page.goto('/search');
  await content(page).locator('input[type="text"]').first().fill(title);
  await content(page).locator('button:has(> mat-icon[fonticon="search"])').click();
  const results = content(page).locator('app-video-card p.font-semibold');
  await expect(results).toHaveText([title]);
  const [player] = await Promise.all([context.waitForEvent('page'), results.first().click()]);
  await expect(player.getByRole('heading', { name: title, exact: true })).toBeVisible();
  return player;
}

const heart = (player: Page) => player.locator('#love-icon mat-icon');
const lovedCount = (player: Page) => player.locator('#loved-count');

test('each user sees only their own loved mark, and both see the same count', async ({ browser }) => {
  /*
    Given the admin and test_user are logged in, each in their own browser
    And the video "keepsake" is loved by nobody
    When the admin loves it
    Then the admin sees it loved, by 1
    When test_user opens it
    Then test_user sees it not loved, by 1
    When test_user loves it
    Then test_user sees it loved, by 2
    When the admin opens it again
    Then the admin sees it loved, by 2
  */
  const admin = await browser.newContext({ storageState: ADMIN_STORAGE_STATE });
  const user = await browser.newContext({ storageState: USER_STORAGE_STATE });
  // Videos enter the library when an admin first browses their directory.
  const browsing = await admin.newPage();
  await openDirectory(browsing, 'Local-resource', 'Resource-1', 'per-user-loved');
  await expect(content(browsing).getByText('keepsake', { exact: true })).toBeVisible();

  const adminPlayer = await openPlayer(admin, 'keepsake');
  await expect(heart(adminPlayer)).toHaveText('favorite_border');
  await expect(lovedCount(adminPlayer)).toHaveText('0');
  await adminPlayer.locator('#love-icon').click();
  await expect(heart(adminPlayer)).toHaveText('favorite');
  await expect(lovedCount(adminPlayer)).toHaveText('1');

  const userPlayer = await openPlayer(user, 'keepsake');
  await expect(heart(userPlayer)).toHaveText('favorite_border');
  await expect(lovedCount(userPlayer)).toHaveText('1');
  await userPlayer.locator('#love-icon').click();
  await expect(heart(userPlayer)).toHaveText('favorite');
  await expect(lovedCount(userPlayer)).toHaveText('2');

  await adminPlayer.reload();
  await expect(heart(adminPlayer)).toHaveText('favorite');
  await expect(lovedCount(adminPlayer)).toHaveText('2');

  await admin.close();
  await user.close();
});
