import { apiRequest } from "@/lib/api/client";
import type { LoginFormValues, RegisterFormValues } from "@/lib/schemas/auth";
import type { SessionUser } from "@/lib/stores/auth-store";

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export function registerUser(values: RegisterFormValues): Promise<SessionUser> {
  return apiRequest<SessionUser>("/api/v1/auth/register", {
    method: "POST",
    body: { tenant_id: values.tenantRef, email: values.email, password: values.password },
  });
}

export function loginUser(values: LoginFormValues): Promise<TokenPair> {
  return apiRequest<TokenPair>("/api/v1/auth/login", {
    method: "POST",
    body: { tenant_id: values.tenantRef, email: values.email, password: values.password },
  });
}

export function fetchMe(accessToken: string): Promise<SessionUser> {
  return apiRequest<SessionUser>("/api/v1/auth/me", { method: "GET", token: accessToken });
}

export function refreshTokens(refreshToken: string): Promise<TokenPair> {
  return apiRequest<TokenPair>("/api/v1/auth/refresh", {
    method: "POST",
    body: { refresh_token: refreshToken },
  });
}

export function logoutUser(accessToken: string, refreshToken: string): Promise<unknown> {
  return apiRequest("/api/v1/auth/logout", {
    method: "POST",
    token: accessToken,
    body: { refresh_token: refreshToken },
  });
}
