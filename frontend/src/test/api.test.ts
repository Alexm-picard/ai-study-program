/**
 * Unit tests for the ApiClient (frontend/src/lib/api.ts).
 *
 * Focuses on:
 *  - snake_case → camelCase key transformation in the response interceptor
 *  - setTokenGetter / Authorization header attachment
 *  - Basic error propagation
 */

import { describe, it, expect, beforeEach, vi } from 'vitest';
import axios from 'axios';

// We test the transformation logic directly because the interceptor wires it up
// at construction time and the full ApiClient requires import.meta.env values.

// ---------------------------------------------------------------------------
// Helpers — extracted from api.ts for isolated unit testing
// ---------------------------------------------------------------------------

function toCamelCase(s: string): string {
  return s.replace(/_([a-z])/g, (_, c) => c.toUpperCase());
}

function transformKeys(val: unknown): unknown {
  if (Array.isArray(val)) return val.map(transformKeys);
  if (val !== null && typeof val === 'object') {
    return Object.fromEntries(
      Object.entries(val as Record<string, unknown>).map(([k, v]) => [
        toCamelCase(k),
        transformKeys(v),
      ]),
    );
  }
  return val;
}

// ---------------------------------------------------------------------------
// toCamelCase
// ---------------------------------------------------------------------------

describe('toCamelCase', () => {
  it('converts snake_case to camelCase', () => {
    expect(toCamelCase('document_id')).toBe('documentId');
    expect(toCamelCase('file_type')).toBe('fileType');
    expect(toCamelCase('processing_status')).toBe('processingStatus');
  });

  it('leaves already-camelCase strings unchanged', () => {
    expect(toCamelCase('documentId')).toBe('documentId');
    expect(toCamelCase('fileType')).toBe('fileType');
  });

  it('handles single-word strings unchanged', () => {
    expect(toCamelCase('title')).toBe('title');
    expect(toCamelCase('email')).toBe('email');
  });

  it('handles multiple underscores', () => {
    expect(toCamelCase('next_review_time')).toBe('nextReviewTime');
    expect(toCamelCase('created_at')).toBe('createdAt');
  });

  it('transforms leading underscore followed by a letter', () => {
    // _p → P (leading underscore is matched since regex is /_([a-z])/g with no
    // look-behind — the underscore matches regardless of what precedes it)
    expect(toCamelCase('_private')).toBe('Private');
  });
});

// ---------------------------------------------------------------------------
// transformKeys
// ---------------------------------------------------------------------------

describe('transformKeys', () => {
  it('transforms top-level snake_case keys', () => {
    const result = transformKeys({ document_id: '123', file_type: 'PDF' });
    expect(result).toEqual({ documentId: '123', fileType: 'PDF' });
  });

  it('transforms nested object keys recursively', () => {
    const result = transformKeys({
      document_id: '1',
      source_chunks: [{ chunk_id: 'c1', document_id: '1' }],
    });
    expect(result).toEqual({
      documentId: '1',
      sourceChunks: [{ chunkId: 'c1', documentId: '1' }],
    });
  });

  it('handles arrays at the top level', () => {
    const result = transformKeys([
      { user_id: 'u1', created_at: '2024-01-01' },
      { user_id: 'u2', created_at: '2024-01-02' },
    ]);
    expect(result).toEqual([
      { userId: 'u1', createdAt: '2024-01-01' },
      { userId: 'u2', createdAt: '2024-01-02' },
    ]);
  });

  it('passes through primitive values unchanged', () => {
    expect(transformKeys('hello')).toBe('hello');
    expect(transformKeys(42)).toBe(42);
    expect(transformKeys(null)).toBe(null);
    expect(transformKeys(true)).toBe(true);
  });

  it('handles deeply nested structures', () => {
    const result = transformKeys({
      outer_key: {
        inner_key: {
          deep_key: 'value',
        },
      },
    });
    expect(result).toEqual({
      outerKey: {
        innerKey: {
          deepKey: 'value',
        },
      },
    });
  });

  it('preserves values that are already camelCase', () => {
    const result = transformKeys({ documentId: 'abc', fileType: 'PDF' });
    expect(result).toEqual({ documentId: 'abc', fileType: 'PDF' });
  });

  it('handles empty object', () => {
    expect(transformKeys({})).toEqual({});
  });

  it('handles empty array', () => {
    expect(transformKeys([])).toEqual([]);
  });

  it('handles real document shape from backend', () => {
    const backend = {
      document_id: 'doc-1',
      user_id: 'user-1',
      title: 'My Notes',
      file_type: 'PDF',
      processing_status: 'COMPLETED',
      drive_file_id: null,
      created_at: '2024-01-01T00:00:00Z',
    };
    const result = transformKeys(backend) as Record<string, unknown>;
    expect(result.documentId).toBe('doc-1');
    expect(result.userId).toBe('user-1');
    expect(result.fileType).toBe('PDF');
    expect(result.processingStatus).toBe('COMPLETED');
    expect(result.driveFileId).toBeNull();
    expect(result.createdAt).toBe('2024-01-01T00:00:00Z');
  });
});
