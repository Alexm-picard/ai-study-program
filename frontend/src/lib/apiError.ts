// Central error-shape extractor for API responses.
// Backend always returns { "detail": "..." } on 4xx/5xx (FastAPI default).
// On 422 validation errors, detail can be an array of pydantic-style items.
// This util normalises any axios / fetch / unknown thrown value into a
// { message, status, raw } record so callers don't repeat the type guard.

export type ApiErrorShape = {
  message: string;
  status?: number;
  requestId?: string;
  raw: unknown;
};

type MaybeAxiosError = {
  response?: {
    status?: number;
    data?: {
      detail?: unknown;
      request_id?: unknown;
      requestId?: unknown;
    };
  };
  message?: unknown;
};

function extractRequestId(
  data: MaybeAxiosError['response'] extends infer R ? R : never,
): string | undefined {
  if (!data || typeof data !== 'object' || !('data' in data)) return undefined;
  const body = (data as { data?: { request_id?: unknown; requestId?: unknown } }).data;
  const id = body?.request_id ?? body?.requestId;
  return typeof id === 'string' ? id : undefined;
}

export function apiError(err: unknown, fallback = 'Request failed'): ApiErrorShape {
  if (err && typeof err === 'object' && 'response' in err) {
    const r = (err as MaybeAxiosError).response;
    const detail = r?.data?.detail;
    const status = typeof r?.status === 'number' ? r.status : undefined;
    const requestId = extractRequestId(r);

    if (typeof detail === 'string' && detail.length > 0) {
      return { message: detail, status, requestId, raw: err };
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0];
      if (first && typeof first === 'object' && 'msg' in first) {
        const msg = (first as { msg?: unknown }).msg;
        if (typeof msg === 'string' && msg.length > 0) {
          return { message: msg, status, requestId, raw: err };
        }
      }
    }
    if (status) {
      return { message: fallback, status, requestId, raw: err };
    }
  }

  if (err instanceof Error && err.message) {
    return { message: err.message, raw: err };
  }

  return { message: fallback, raw: err };
}

export function apiErrorMessage(err: unknown, fallback = 'Request failed'): string {
  return apiError(err, fallback).message;
}
