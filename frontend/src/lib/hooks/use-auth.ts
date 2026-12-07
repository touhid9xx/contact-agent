"use client";

import { useMutation } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import * as authApi from "@/lib/api/auth";
import type { LoginFormValues, RegisterFormValues } from "@/lib/schemas/auth";
import { useAuthStore } from "@/lib/stores/auth-store";

export const ACCESS_TOKEN_COOKIE = "access_token";

export function setAccessTokenCookie(token: string, maxAgeSeconds: number): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  document.cookie = `${ACCESS_TOKEN_COOKIE}=${encodeURIComponent(token)}; Path=/; Max-Age=${maxAgeSeconds}; SameSite=Lax${secure}`;
}

export function clearAccessTokenCookie(): void {
  document.cookie = `${ACCESS_TOKEN_COOKIE}=; Path=/; Max-Age=0; SameSite=Lax`;
}

export function useAuth() {
  const router = useRouter();
  const user = useAuthStore((state) => state.user);
  const accessToken = useAuthStore((state) => state.accessToken);
  const refreshToken = useAuthStore((state) => state.refreshToken);
  const setSession = useAuthStore((state) => state.setSession);
  const clearSession = useAuthStore((state) => state.clearSession);

  const loginMutation = useMutation({
    mutationFn: async (values: LoginFormValues) => {
      const pair = await authApi.loginUser(values);
      const me = await authApi.fetchMe(pair.access_token);
      return { pair, me };
    },
    onSuccess: ({ pair, me }) => {
      setSession(me, pair.access_token, pair.refresh_token);
      setAccessTokenCookie(pair.access_token, pair.expires_in);
      toast.success(`Signed in as ${me.email}`);
    },
  });

  const registerMutation = useMutation({
    mutationFn: (values: RegisterFormValues) => authApi.registerUser(values),
    onSuccess: () => {
      toast.success("Account created — sign in to continue");
    },
  });

  const logoutMutation = useMutation({
    mutationFn: async () => {
      if (accessToken && refreshToken) {
        try {
          await authApi.logoutUser(accessToken, refreshToken);
        } catch {
          // Local sign-out proceeds even if revocation fails (e.g. expired).
        }
      }
    },
    onSettled: () => {
      clearSession();
      clearAccessTokenCookie();
    },
  });

  async function signIn(values: LoginFormValues, nextPath?: string | null): Promise<void> {
    await loginMutation.mutateAsync(values);
    router.push(nextPath && nextPath.startsWith("/") ? nextPath : "/dashboard");
  }

  async function signUp(values: RegisterFormValues): Promise<void> {
    await registerMutation.mutateAsync(values);
    router.push("/login");
  }

  async function signOut(): Promise<void> {
    await logoutMutation.mutateAsync();
    router.push("/login");
  }

  return {
    user,
    isAuthenticated: Boolean(user && accessToken),
    loginMutation,
    registerMutation,
    logoutMutation,
    signIn,
    signUp,
    signOut,
  };
}
