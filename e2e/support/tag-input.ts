import { expect, Locator } from '@playwright/test';

/**
 * Types a tag and presses Enter. Enter is only taken once the suggestions for the typed text
 * have arrived, and taking it empties the input, so Enter is pressed again until it is.
 */
export async function enterTag(input: Locator, tag: string) {
  await input.fill(tag);
  await expect(async () => {
    await input.press('Enter');
    await expect(input).toHaveValue('', { timeout: 1_000 });
  }).toPass();
}
