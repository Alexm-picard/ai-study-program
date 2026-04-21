/**
 * E2E: Authentication flow
 *
 * Verifies that:
 *  - Unauthenticated users land on the home/login page
 *  - The marketing landing page is publicly accessible
 *  - Protected routes redirect to login
 *
 * NOTE: Full sign-in with real Clerk credentials is not tested here because
 * it requires live Clerk secrets. These tests validate the routing and
 * redirect behaviour that does NOT require authentication.
 */

import { test, expect } from '@playwright/test';

test.describe('Authentication routing', () => {
  test('landing page is publicly accessible', async ({ page }) => {
    await page.goto('/');
    // The marketing landing page should render without auth
    await expect(page).toHaveTitle(/StudyForesight/i);
    // Should not be redirected to login
    await expect(page).not.toHaveURL(/\/login/);
  });

  test('protected route /dashboard redirects to login when unauthenticated', async ({
    page,
  }) => {
    await page.goto('/dashboard');
    // Clerk's <ProtectedRoute> should redirect to login
    await expect(page).toHaveURL(/\/(login|sign-in)/i, { timeout: 10_000 });
  });

  test('protected route /documents redirects to login when unauthenticated', async ({
    page,
  }) => {
    await page.goto('/documents');
    await expect(page).toHaveURL(/\/(login|sign-in)/i, { timeout: 10_000 });
  });

  test('protected route /flashcards redirects to login when unauthenticated', async ({
    page,
  }) => {
    await page.goto('/flashcards');
    await expect(page).toHaveURL(/\/(login|sign-in)/i, { timeout: 10_000 });
  });

  test('protected route /study redirects to login when unauthenticated', async ({
    page,
  }) => {
    await page.goto('/study');
    await expect(page).toHaveURL(/\/(login|sign-in)/i, { timeout: 10_000 });
  });

  test('login page renders sign-in form', async ({ page }) => {
    await page.goto('/login');
    // Clerk renders a sign-in widget — check the page doesn't error
    await expect(page).not.toHaveTitle(/Error/i);
    // Page should contain some recognisable text
    await expect(page.locator('body')).not.toBeEmpty();
  });
});
