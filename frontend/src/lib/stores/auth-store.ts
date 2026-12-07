import { create } from "zustand";

/**
 * Session/UI state ONLY (who is signed in + access token for headers).
 * Server data NEVER lives here — that is TanStack Query's job (see providers).
 */
export interface SessionUser {
  id: string;
  email: string;
  role: "admin" | "operator" | "viewer";
}

interface AuthState {
  user: SessionUser | null;
  accessToken: string | null;
  setSession: (user: SessionUser, accessToken: string) => void;
  clearSession: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  accessToken: null,
  setSession: (user, accessToken) => set({ user, accessToken }),
  clearSession: () => set({ user: null, accessToken: null }),
}));
