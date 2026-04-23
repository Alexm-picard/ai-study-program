/**
 * E2E: Full RAG round-trip — upload → process → query
 *
 * This is a backend API-level E2E that exercises the full document ingest +
 * retrieval pipeline against a real backend. It uses Playwright's `request`
 * fixture to bypass the Clerk-widget UI gate and drive the API directly with
 * a pre-minted session JWT.
 *
 * Opt-in via environment:
 *   E2E_BACKEND_URL     — e.g. https://staging.api.studyforesight.app
 *   E2E_CLERK_JWT       — a valid Clerk session token (not a publishable key)
 *
 * When either variable is missing the entire suite skips — the test reports
 * the skip explicitly rather than silently passing, so the absence of the
 * opt-in wiring is visible in CI output. This is the single most valuable
 * integration check in the project: a real upload, a real embedding, a real
 * pgvector search, a real LLM call.
 */

import { test, expect, type APIRequestContext } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const BACKEND_URL = process.env.E2E_BACKEND_URL;
const CLERK_JWT = process.env.E2E_CLERK_JWT;
const __dirname_e2e = dirname(fileURLToPath(import.meta.url));
const FIXTURE_PATH = resolve(__dirname_e2e, 'fixtures/sample-study-note.txt');

// Skip-guard: if the opt-in creds aren't provisioned, skip the whole file with
// a clear message. `test.skip()` at the suite level is preferred over silent
// returns because it surfaces in the Playwright report.
test.describe('RAG round-trip (upload → process → query)', () => {
  test.skip(
    !BACKEND_URL || !CLERK_JWT,
    'Set E2E_BACKEND_URL and E2E_CLERK_JWT to enable the full RAG round-trip E2E. ' +
      'Skipped by default so CI does not require live Clerk secrets.',
  );

  // Processing is async: upload returns 202, background worker processes,
  // status flips to COMPLETED. Give it up to 60s in CI (cold starts + LLM call).
  const PROCESSING_TIMEOUT_MS = 60_000;
  const POLL_INTERVAL_MS = 2_000;

  test('uploads a study note, waits for processing, and answers a RAG question', async ({
    request,
  }) => {
    const authed = await buildAuthedContext(request);

    // --- Step 1: upload ---------------------------------------------------
    const fileContent = readFileSync(FIXTURE_PATH);
    const uploadRes = await authed.post('/documents/upload', {
      multipart: {
        file: {
          name: 'sample-study-note.txt',
          mimeType: 'text/plain',
          buffer: fileContent,
        },
        title: 'E2E Sample Study Note',
      },
    });

    expect(uploadRes.status(), 'upload should return 202 Accepted').toBe(202);
    const uploadBody = await uploadRes.json();
    expect(uploadBody).toMatchObject({
      document_id: expect.any(String),
      status: expect.any(String),
      storage_uri: expect.any(String),
    });
    const documentId: string = uploadBody.document_id;

    // --- Step 2: poll until processed ------------------------------------
    const finalStatus = await pollUntilTerminal(
      authed,
      documentId,
      PROCESSING_TIMEOUT_MS,
      POLL_INTERVAL_MS,
    );
    expect(
      finalStatus,
      `document ${documentId} should reach COMPLETED; last status was ${finalStatus}`,
    ).toBe('COMPLETED');

    // --- Step 3: ask a RAG question --------------------------------------
    const queryRes = await authed.post('/study/query', {
      data: {
        question: 'What pigment absorbs light during photosynthesis?',
        document_id: documentId,
      },
    });
    expect(queryRes.status(), 'query should return 200').toBe(200);
    const queryBody = await queryRes.json();

    expect(queryBody).toMatchObject({
      answer: expect.any(String),
      source_chunks: expect.any(Array),
      follow_up_questions: expect.any(Array),
      confidence: expect.any(Number),
      cached: expect.any(Boolean),
    });
    expect(queryBody.answer.length).toBeGreaterThan(0);
    // Retrieval should find at least one chunk from the document we just
    // uploaded. If this fails, the embedding or pgvector search is broken.
    expect(queryBody.source_chunks.length).toBeGreaterThan(0);

    // --- Step 4: cleanup --------------------------------------------------
    const deleteRes = await authed.delete(`/documents/${documentId}`);
    expect([200, 202, 204]).toContain(deleteRes.status());
  });
});

async function buildAuthedContext(
  request: APIRequestContext,
): Promise<APIRequestContext> {
  // Playwright's request fixture is already a context — we just wrap it so
  // every call carries the Bearer header and hits the backend origin.
  // Using the ambient fixture avoids needing `request.newContext()` which
  // requires a fresh storage state.
  return new Proxy(request, {
    get(target, prop: keyof APIRequestContext) {
      const value = target[prop];
      if (typeof value !== 'function') return value;
      if (!['get', 'post', 'put', 'patch', 'delete', 'fetch'].includes(String(prop))) {
        return value.bind(target);
      }
      return (url: string, options: Parameters<typeof target.get>[1] = {}) => {
        const fullUrl = url.startsWith('http')
          ? url
          : `${BACKEND_URL!.replace(/\/$/, '')}${url}`;
        const headers = {
          Authorization: `Bearer ${CLERK_JWT}`,
          ...(options?.headers ?? {}),
        };
        return (value as (u: string, o: unknown) => unknown).call(target, fullUrl, {
          ...options,
          headers,
        });
      };
    },
  });
}

async function pollUntilTerminal(
  request: APIRequestContext,
  documentId: string,
  timeoutMs: number,
  intervalMs: number,
): Promise<string> {
  const deadline = Date.now() + timeoutMs;
  let lastStatus = 'UNKNOWN';
  while (Date.now() < deadline) {
    const res = await request.get(`/documents/${documentId}`);
    if (res.status() === 200) {
      const body = await res.json();
      lastStatus = body.processing_status ?? lastStatus;
      if (['COMPLETED', 'FAILED'].includes(lastStatus)) return lastStatus;
    }
    await new Promise((r) => setTimeout(r, intervalMs));
  }
  return lastStatus;
}
