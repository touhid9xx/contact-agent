import { create } from "zustand";
import { persist } from "zustand/middleware";

/**
 * Session/UI state ONLY (signed-in user + tokens for API headers).
 * Server data NEVER lives here — that is TanStack Query's job (see providers).
 * Persisted to localStorage so a reload keeps the session; the route guard
 * (src/proxy.ts) reads the mirrored access_token cookie. DEV-STAGE NOTE: a
 * JS-readable cookie/localStorage tokens are XSS-exposed — production must
 * move to httpOnly cookies set by the backend (recorded in agent.md).
 */
export interface SessionUser {
  id: string;
  email: string;
  role: "admin" | "operator" | "viewer";
}

interface AuthState {
  user: SessionUser | null;
  accessToken: string | null;
  refreshToken: string | null;
  setSession: (user: SessionUser, accessToken: string, refreshToken: string) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      refreshToken: null,
      setSession: (user, accessToken, refreshToken) => set({ user, accessToken, refreshToken }),
      clearSession: () => set({ user: null, accessToken: null, refreshToken: null }),
    }),
    {
      name: "contract-agent-auth",
      partialize: (state) => ({
        user: state.user,
        accessToken: state.accessToken,
        refreshToken: state.refreshToken,
      }),
    },
  ),
);
