/**
 * E2E: Accessibility (axe-core via @axe-core/playwright)
 *
 * Runs automated WCAG 2.1 checks on public pages.
 * Install: npm install -D @axe-core/playwright
 *
 * These tests run on pages that don't require authentication so they
 * can execute in CI without live Clerk credentials.
 */

import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

test.describe('Accessibility — public pages', () => {
  test('landing page has no critical WCAG violations', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('networkidle');

    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa'])
      .exclude('[data-clerk-component]') // Clerk renders its own accessible widgets
      .analyze();

    // Filter to critical/serious violations only
    const serious = results.violations.filter((v) =>
      ['critical', 'serious'].includes(v.impact ?? '')
    );
    expect(serious).toHaveLength(0);
  });

  test('login page has no critical WCAG violations', async ({ page }) => {
    await page.goto('/login');
    await page.waitForLoadState('networkidle');

    const results = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa'])
      .exclude('[data-clerk-component]')
      .analyze();

    const serious = results.violations.filter((v) =>
      ['critical', 'serious'].includes(v.impact ?? '')
    );
    expect(serious).toHaveLength(0);
  });
});
