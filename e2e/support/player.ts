import { BrowserContext, expect, Page } from '@playwright/test';
import { content } from './file-browser';

/** Searches the video by title and opens its player, which the card opens in a new tab. */
export async function openPlayer(context: BrowserContext, title: string): Promise<Page> {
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

export const heart = (player: Page) => player.locator('#love-icon mat-icon');
export const lovedCount = (player: Page) => player.locator('#loved-count');
