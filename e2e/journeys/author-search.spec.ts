import { expect, test } from '@playwright/test';
import { cell, content, editVideo, openDirectory } from '../support/file-browser';
import { foundVideos, searchButton } from '../support/search';

/*
  Finding an author and looking through their videos. Uses only the seeded "author-search"
  directory of Local-resource/Resource-1.
*/

test('an author is found by name, and going back from their page returns to the results', async ({ page }) => {
  /*
    Scenario: E2
    Given "canyon" and "glacier" by "Marlowe Finch", and "meadow" by "Marlowe Reed"
    When the user picks "Authors" on the search page and searches "marlowe"
    Then "Marlowe Finch" is listed with "2 videos" and "Marlowe Reed" with "1 video"
    When the user opens "Marlowe Finch"
    Then the author page shows "canyon" and "glacier"
    When the user goes back
    Then the same two authors are listed again
  */
  await openDirectory(page, 'Local-resource', 'Resource-1', 'author-search');
  for (const [video, author] of [['canyon', 'Marlowe Finch'], ['glacier', 'Marlowe Finch'], ['meadow', 'Marlowe Reed']]) {
    await editVideo(page, video, { author });
    await expect(await cell(page, video, 'Author')).toHaveText(author);
  }

  await page.goto('/search');
  await content(page).getByRole('button', { name: /^Search for/ }).click();
  await page.getByRole('menuitemradio', { name: 'Authors' }).click();
  await content(page).getByRole('combobox', { name: 'Author name', exact: true }).fill('marlowe');
  await searchButton(page).click();

  const authors = content(page).locator('li a');
  const listed = async () => (await authors.allInnerTexts()).map(t => t.trim().split(/\s*\n\s*/)).sort();
  const both = [['Marlowe Finch', '2 videos'], ['Marlowe Reed', '1 video']];
  await expect.poll(listed).toEqual(both);

  await authors.filter({ hasText: 'Marlowe Finch' }).click();
  await expect(page).toHaveURL(/\/author\/Marlowe%20Finch$/);
  await expect(page.getByRole('heading', { name: 'Marlowe Finch' })).toBeVisible();
  await expect.poll(async () => (await foundVideos(page).allInnerTexts()).sort()).toEqual(['canyon', 'glacier']);

  await page.goBack();
  await expect.poll(listed).toEqual(both);
});
