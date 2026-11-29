import { expect, Page, test } from '@playwright/test';
import { ADMIN_STORAGE_STATE, e2eEnv, USER_STORAGE_STATE } from '../support/global-setup';
import { content, openDirectory } from '../support/file-browser';
import { heart, openPlayer } from '../support/player';

/*
  test_user's own page: what they watch and love shows up in their History and Loved
  lists, and a rename shows up in the header. Uses only the seeded "me-page" directory of
  Local-resource/Resource-1.
*/

const env = e2eEnv();
const usernameSection = (page: Page) => page.locator('section[aria-label="Username"]');
const cards = (page: Page) => content(page).locator('app-video-card p.font-semibold');

async function rename(page: Page, username: string) {
  await page.locator('#profile-username').fill(username);
  await page.getByRole('button', { name: 'Save username' }).click();
  await expect(usernameSection(page).getByRole('status')).toHaveText('Username changed');
}

test("a user's viewing and loving fill their own pages, and a rename reaches the header", async ({ browser }) => {
  /*
    Given test_user is logged in, and the video "souvenir" has entered the library
    When test_user plays "souvenir" and loves it
    And opens their own page from the sidebar
    Then they land on the profile, which shows their username
    And their History and Loved lists both show "souvenir"
    When they change their username
    Then the header shows the new name
  */
  const admin = await browser.newContext({ storageState: ADMIN_STORAGE_STATE });
  // Videos enter the library when an admin first browses their directory.
  const browsing = await admin.newPage();
  await openDirectory(browsing, 'Local-resource', 'Resource-1', 'me-page');
  await expect(content(browsing).getByText('souvenir', { exact: true })).toBeVisible();
  await admin.close();

  const user = await browser.newContext({ storageState: USER_STORAGE_STATE });
  const player = await openPlayer(user, 'souvenir');
  const views = player.getByText('Views:').locator('xpath=following-sibling::span');
  await player.getByRole('button', { name: /^play/i }).first().click();
  await expect(views).toHaveText('1');
  await player.locator('#love-icon').click();
  await expect(heart(player)).toHaveText('favorite');

  const page = await user.newPage();
  await page.goto('/home');
  await page.getByRole('link', { name: 'My page' }).click();
  await expect(page).toHaveURL(/\/me\/profile$/);
  const username = env['TEST_USER_USERNAME'];
  await expect(usernameSection(page)).toContainText(username);

  await page.getByRole('link', { name: 'History' }).click();
  await expect(page).toHaveURL(/\/me\/history$/);
  await expect(cards(page)).toHaveText(['souvenir']);

  await page.getByRole('link', { name: 'Loved' }).click();
  await expect(page).toHaveURL(/\/me\/loved$/);
  await expect(cards(page)).toHaveText(['souvenir']);

  await page.getByRole('link', { name: 'Profile' }).click();
  const renamed = `${username}-2`;
  try {
    await rename(page, renamed);
    await expect(page.locator('app-header')).toContainText(renamed);
  } finally {
    // Other journeys log in as test_user by name.
    await rename(page, username);
  }

  await user.close();
});
