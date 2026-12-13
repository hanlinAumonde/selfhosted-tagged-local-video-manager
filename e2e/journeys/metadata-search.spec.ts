import { expect, test } from '@playwright/test';
import { cell, content, editVideo, openDirectory, tagsOf } from '../support/file-browser';
import { foundVideos } from '../support/search';
import { enterTag } from '../support/tag-input';

/*
  Metadata written in the file browser is what the search page and the player read.
  Uses only the seeded "editing" directory of Local-resource/Resource-1.
*/

test('a video edited in the file browser is found by the search page and shows its new details', async ({ page, context }) => {
  /*
    Scenario: E1
    Given Local-resource/Resource-1/editing holds "postcard.mp4", never edited
    When the user edits "postcard" in the file browser: title "Sunset postcard", author "Ana", tags "beach" and "summer"
    Then its row shows title "Sunset postcard", author "Ana" and tags "beach" and "summer"
    When the user searches for the tag "beach" and author "Ana" on the search page
    Then "Sunset postcard" is the only result
    When the user refreshes the page
    Then the tag and the author are still filled in, and the result is the same
    When the user opens it from the results
    Then the player page shows "Sunset postcard" by "Ana", tagged "beach" and "summer"
  */
  await openDirectory(page, 'Local-resource', 'Resource-1', 'editing');
  await editVideo(page, 'postcard', { title: 'Sunset postcard', author: 'Ana', addTags: ['beach', 'summer'] });

  await expect(await cell(page, 'Sunset postcard', 'Author')).toHaveText('Ana');
  await expect.poll(() => tagsOf(page, 'Sunset postcard')).toEqual(['beach', 'summer']);

  await page.goto('/search');
  const tagInput = content(page).getByRole('combobox', { name: 'Tags', exact: true });
  const author = content(page).getByRole('combobox', { name: 'Author', exact: true });
  const searchedTags = content(page).locator('mat-chip span.font-medium');
  const results = foundVideos(page);
  await enterTag(tagInput, 'beach');
  await expect(searchedTags).toHaveText(['beach']);
  await author.fill('Ana');
  await author.press('Enter');
  await expect(page).toHaveURL(/tag=beach&author=Ana/);
  await expect(results).toHaveText(['Sunset postcard']);

  await page.reload();
  await expect(searchedTags).toHaveText(['beach']);
  await expect(author).toHaveValue('Ana');
  await expect(results).toHaveText(['Sunset postcard']);

  const [player] = await Promise.all([context.waitForEvent('page'), results.first().click()]);
  await expect(player.getByRole('heading', { name: 'Sunset postcard', exact: true })).toBeVisible();
  await expect(player.getByText('Author:').locator('xpath=following-sibling::a')).toHaveText('Ana');
  const tags = player.getByText('Tags:').locator('xpath=following-sibling::a');
  await expect.poll(async () => (await tags.allInnerTexts()).map(t => t.trim()).sort()).toEqual(['beach', 'summer']);
});
