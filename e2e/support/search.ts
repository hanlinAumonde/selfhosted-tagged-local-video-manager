import { Page } from '@playwright/test';
import { content } from './file-browser';

export const searchButton = (page: Page) => content(page).getByRole('button', { name: 'Search', exact: true });

/** Names of the videos a search found, or an author page lists. */
export const foundVideos = (page: Page) => content(page).locator('app-video-card p.font-semibold');

/** Opens the search page and searches videos by title. */
export async function searchByTitle(page: Page, title: string) {
  await page.goto('/search');
  await content(page).getByRole('combobox', { name: 'Title', exact: true }).fill(title);
  await searchButton(page).click();
}
