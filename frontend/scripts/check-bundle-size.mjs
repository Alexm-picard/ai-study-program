#!/usr/bin/env node
/**
 * Bundle-size gate. Run after ``vite build``; fails the build if any
 * tracked entry chunk exceeds its budget.
 *
 * Budgets are gzipped, in KB. They follow the gap-to-8+ plan target
 * of ``≤ 250 KB gzip on the initial route`` plus separate caps for
 * known-fat lazy chunks (PDF rendering, the Yjs collab editor).
 *
 * To loosen a budget: do it in this file with a comment explaining
 * the trade-off, NOT by raising the floor silently.
 */

import { readdirSync, readFileSync, statSync } from 'node:fs';
import { gzipSync } from 'node:zlib';
import { join } from 'node:path';
import process from 'node:process';

const DIST_DIR = new URL('../dist/assets/', import.meta.url).pathname;

/**
 * Each rule matches a filename pattern and asserts an upper-bound on
 * the gzipped size in bytes. Patterns are regular expressions.
 *
 * The order matters: each entry chunk is matched against the FIRST
 * rule whose pattern hits. So put more-specific rules (e.g. ``pdf-``)
 * before the catch-all (``index-``).
 */
const RULES = [
  // Initial route — everything the user pays for on first paint.
  // Plan target: ≤ 250 KB gzip.
  { pattern: /^index-[\w-]+\.js$/, maxKb: 250, label: 'initial route (index)' },
  // PDF rendering. Lazy-loaded only when a PDF preview is rendered.
  // pdf.js is heavy by nature; cap at the current size + 30 KB
  // headroom to catch accidental upgrades.
  { pattern: /^pdf-[\w-]+\.js$/, maxKb: 160, label: 'PDF renderer' },
  // StudyDocs — Yjs + Tiptap + collaboration cursors. Lazy-loaded.
  // Genuinely heavy; the budget trades off with future feature work.
  { pattern: /^StudyDocs-[\w-]+\.js$/, maxKb: 280, label: 'StudyDocs (collaborative editor)' },
  // App-shared chunk between routes.
  { pattern: /^app-[\w-]+\.js$/, maxKb: 80, label: 'shared app chunk' },
];

function fileExists(path) {
  try {
    statSync(path);
    return true;
  } catch {
    return false;
  }
}

if (!fileExists(DIST_DIR)) {
  console.error(`Bundle gate: ${DIST_DIR} doesn't exist. Run 'npm run build' first.`);
  process.exit(2);
}

const violations = [];
const passed = [];

for (const rule of RULES) {
  const matches = readdirSync(DIST_DIR).filter((f) => rule.pattern.test(f));
  if (matches.length === 0) {
    // The chunk is conditional (e.g. PDF only present in some builds).
    // Soft-skip rather than fail — if the chunk vanished entirely it'll
    // be obvious in the dist diff.
    continue;
  }
  for (const filename of matches) {
    const buf = readFileSync(join(DIST_DIR, filename));
    const gzipped = gzipSync(buf, { level: 9 });
    const sizeKb = gzipped.length / 1024;
    const result = { filename, label: rule.label, sizeKb, maxKb: rule.maxKb };
    if (sizeKb > rule.maxKb) {
      violations.push(result);
    } else {
      passed.push(result);
    }
  }
}

console.log('Bundle size budget report');
console.log('-------------------------');
for (const r of [...passed, ...violations]) {
  const icon = r.sizeKb > r.maxKb ? '❌' : '✅';
  console.log(
    `${icon}  ${r.label.padEnd(35)} ${r.filename.padEnd(45)} ${r.sizeKb.toFixed(1)} / ${r.maxKb} KB gz`,
  );
}

if (violations.length > 0) {
  console.error('');
  console.error(`${violations.length} bundle(s) exceeded budget.`);
  console.error(
    'Either: (a) split the chunk via dynamic import(), (b) remove the offending dep,',
  );
  console.error('or (c) raise the budget in scripts/check-bundle-size.mjs with a justification.');
  process.exit(1);
}

console.log('');
console.log(`✅ ${passed.length} bundle(s) within budget.`);
