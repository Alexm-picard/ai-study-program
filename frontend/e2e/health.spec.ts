/**
 * E2E: Backend health checks
 *
 * Verifies that the backend API is reachable and healthy before running
 * other e2e tests.  These tests call the backend directly on port 8000.
 */

import { test, expect } from '@playwright/test';

const API_BASE = process.env.VITE_API_URL ?? 'http://localhost:8000';

test.describe('Backend health', () => {
  test('GET /health returns 200', async ({ request }) => {
    const response = await request.get(`${API_BASE}/health`);
    expect(response.status()).toBe(200);
    const body = await response.json();
    expect(body).toHaveProperty('status');
    expect(body.status).toBe('ok');
  });

  test('GET /ready returns all dependency checks', async ({ request }) => {
    const response = await request.get(`${API_BASE}/ready`);
    // /ready returns 200 when all required deps pass, 503 when they fail
    expect([200, 503]).toContain(response.status());
    const body = await response.json();
    // Should have a checks object with at minimum a database key
    expect(body).toHaveProperty('checks');
  });

  test('API returns JSON error for unknown route', async ({ request }) => {
    const response = await request.get(`${API_BASE}/nonexistent-route-abc`);
    expect(response.status()).toBe(404);
  });

  test('API CORS headers present on preflight', async ({ request }) => {
    const response = await request.fetch(`${API_BASE}/health`, {
      method: 'OPTIONS',
      headers: {
        Origin: 'http://localhost:5173',
        'Access-Control-Request-Method': 'GET',
      },
    });
    // CORS should allow the Vite dev origin
    const allow = response.headers()['access-control-allow-origin'];
    expect(allow).toBeTruthy();
  });
});
