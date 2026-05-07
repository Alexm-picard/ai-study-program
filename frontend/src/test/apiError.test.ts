import { describe, it, expect } from 'vitest';
import { apiError, apiErrorMessage } from '../lib/apiError';

describe('apiError', () => {
  it('extracts FastAPI string detail', () => {
    const err = { response: { status: 400, data: { detail: 'nope' } } };
    expect(apiError(err)).toEqual({
      message: 'nope',
      status: 400,
      requestId: undefined,
      raw: err,
    });
  });

  it('extracts pydantic-style array detail', () => {
    const err = {
      response: { status: 422, data: { detail: [{ msg: 'bad field' }] } },
    };
    expect(apiError(err).message).toBe('bad field');
    expect(apiError(err).status).toBe(422);
  });

  it('returns fallback when status is present but detail is missing', () => {
    const err = { response: { status: 500, data: {} } };
    expect(apiError(err, 'boom').message).toBe('boom');
    expect(apiError(err, 'boom').status).toBe(500);
  });

  it('captures request_id from error body when present', () => {
    const err = {
      response: { status: 500, data: { detail: 'oops', request_id: 'abc-123' } },
    };
    expect(apiError(err).requestId).toBe('abc-123');
  });

  it('falls back to Error.message for non-axios errors', () => {
    const err = new Error('network down');
    expect(apiError(err).message).toBe('network down');
    expect(apiError(err).status).toBeUndefined();
  });

  it('falls back to default for fully opaque errors', () => {
    expect(apiError('mystery').message).toBe('Request failed');
    expect(apiError(null, 'custom').message).toBe('custom');
    expect(apiError(undefined).message).toBe('Request failed');
  });

  it('ignores empty string detail and falls back', () => {
    const err = { response: { status: 503, data: { detail: '' } } };
    expect(apiError(err, 'svc down').message).toBe('svc down');
  });

  it('apiErrorMessage returns just the string', () => {
    const err = { response: { status: 400, data: { detail: 'hi' } } };
    expect(apiErrorMessage(err)).toBe('hi');
  });
});
