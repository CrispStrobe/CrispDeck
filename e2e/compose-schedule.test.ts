import { test, expect } from '@playwright/test';

test.describe('Compose — Quick Schedule', () => {
  test('compose page has the draft and schedule menu', async ({ page }) => {
    await page.goto('/compose');
    await expect(page.getByRole('button', { name: 'Draft and schedule', exact: true })).toBeVisible({ timeout: 10000 });
  });

  test('clicking Schedule shows date/time picker', async ({ page }) => {
    await page.goto('/compose');
    // Wait for page to load, then fill text to enable Schedule button
    const textarea = page.locator('textarea');
    await expect(textarea).toBeVisible({ timeout: 15000 });
    await textarea.fill('Test post');
    await page.getByRole('button', { name: 'Draft and schedule', exact: true }).click();
    await expect(page.locator('input[type="date"]')).toBeVisible();
    await expect(page.locator('input[type="time"]')).toBeVisible();
    await expect(page.locator('button:has-text("Schedule Post")')).toBeVisible();
  });

  test('Schedule Post button is disabled without date/time', async ({ page }) => {
    await page.goto('/compose');
    const textarea = page.locator('textarea');
    await expect(textarea).toBeVisible({ timeout: 15000 });
    await textarea.fill('Test post for scheduling');
    await page.getByRole('button', { name: 'Draft and schedule', exact: true }).click();
    const scheduleBtn = page.locator('button:has-text("Schedule Post")');
    await expect(scheduleBtn).toBeDisabled();
  });
});
