/**
 * Typed API client.
 *
 * Base URL comes from NEXT_PUBLIC_API_BASE_URL (public, build-time env) and
 * defaults to the local uvicorn dev server. Errors are normalized to ApiError
 * using the backend envelope: { error: { code, message, request_id } }.
 */
export const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;

  constructor(status: number, code: string, message: string, requestId: string | null) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

interface ErrorEnvelope {
  error?: { code?: string; message?: string; request_id?: string };
}

interface ApiRequestInit extends Omit<RequestInit, "body"> {
  token?: string | null;
  body?: unknown;
}

async function toApiError(response: Response): Promise<ApiError> {
  const fallback = new ApiError(
    response.status,
    "HTTP_ERROR",
    `Request failed with status ${response.status}`,
    null,
  );
  try {
    const envelope = (await response.json()) as ErrorEnvelope;
    const error = envelope.error;
    if (!error) return fallback;
    return new ApiError(
      response.status,
      error.code ?? "HTTP_ERROR",
      error.message ?? fallback.message,
      error.request_id ?? null,
    );
  } catch {
    return fallback;
  }
}

export async function apiRequest<T>(path: string, init: ApiRequestInit = {}): Promise<T> {
  const { token, body, headers, ...rest } = init;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: {
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (!response.ok) {
    throw await toApiError(response);
  }
  return (await response.json()) as T;
}

export const api = {
  get: <T>(path: string, token?: string | null) =>
    apiRequest<T>(path, { method: "GET", token }),
  post: <T>(path: string, body: unknown, token?: string | null) =>
    apiRequest<T>(path, { method: "POST", body, token }),
  patch: <T>(path: string, body: unknown, token?: string | null) =>
    apiRequest<T>(path, { method: "PATCH", body, token }),
  delete: <T>(path: string, token?: string | null) =>
    apiRequest<T>(path, { method: "DELETE", token }),
};
