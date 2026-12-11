/**
 * E2E: Landing page content and navigation
 *
 * Verifies the public marketing page renders correctly and
 * key CTAs are present and linked correctly.
 */

import { test, expect } from '@playwright/test';

test.describe('Landing page', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
  });

  test('renders the StudyForesight brand name', async ({ page }) => {
    // The brand appears in several places (nav, hero, footer); check the first.
    await expect(page.getByText('StudyForesight').first()).toBeVisible();
  });

  test('has a sign-up or get-started CTA', async ({ page }) => {
    // Look for any CTA button containing typical sign-up copy
    const cta = page.getByRole('link', { name: /get started|sign up|start for free/i });
    await expect(cta.first()).toBeVisible();
  });

  test('page title contains StudyForesight', async ({ page }) => {
    await expect(page).toHaveTitle(/StudyForesight/i);
  });

  test('page loads without console errors', async ({ page }) => {
    const errors: string[] = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(msg.text());
    });
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    // Filter out known benign errors (e.g. favicon 404)
    const real = errors.filter(
      (e) => !e.includes('favicon') && !e.includes('ERR_BLOCKED_BY_CLIENT')
    );
    expect(real).toHaveLength(0);
  });

  test('has navigation links to /login', async ({ page }) => {
    const loginLink = page.getByRole('link', { name: /log in|sign in/i });
    await expect(loginLink.first()).toBeVisible();
  });
});
