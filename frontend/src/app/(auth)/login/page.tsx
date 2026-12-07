"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { useAuth } from "@/lib/hooks/use-auth";
import { loginSchema, type LoginFormValues } from "@/lib/schemas/auth";

function LoginForm() {
  const searchParams = useSearchParams();
  const next = searchParams.get("next");
  const { signIn, loginMutation } = useAuth();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { tenantId: "", email: "", password: "" },
  });

  const onSubmit = async (values: LoginFormValues) => {
    try {
      await signIn(values, next);
    } catch {
      // Server/validation error surfaces from loginMutation.error below.
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Sign in</CardTitle>
        <CardDescription>Access your contract operations dashboard.</CardDescription>
      </CardHeader>
      <CardContent>
        <form data-testid="login-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="login-tenant">Tenant ID</Label>
            <Input
              id="login-tenant"
              data-testid="login-tenant"
              placeholder="11111111-1111-1111-1111-111111111111"
              autoComplete="organization"
              aria-invalid={Boolean(errors.tenantId)}
              {...register("tenantId")}
            />
            {errors.tenantId ? (
              <p role="alert" className="text-sm text-destructive">
                {errors.tenantId.message}
              </p>
            ) : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="login-email">Email</Label>
            <Input
              id="login-email"
              data-testid="login-email"
              type="email"
              autoComplete="username"
              placeholder="ada@example.com"
              aria-invalid={Boolean(errors.email)}
              {...register("email")}
            />
            {errors.email ? (
              <p role="alert" className="text-sm text-destructive">
                {errors.email.message}
              </p>
            ) : null}
          </div>
          <div className="space-y-2">
            <Label htmlFor="login-password">Password</Label>
            <Input
              id="login-password"
              data-testid="login-password"
              type="password"
              autoComplete="current-password"
              aria-invalid={Boolean(errors.password)}
              {...register("password")}
            />
            {errors.password ? (
              <p role="alert" className="text-sm text-destructive">
                {errors.password.message}
              </p>
            ) : null}
          </div>
          {loginMutation.error instanceof ApiError ? (
            <p data-testid="login-error" role="alert" className="text-sm text-destructive">
              {loginMutation.error.message}
            </p>
          ) : null}
          <Button type="submit" data-testid="login-submit" className="w-full" disabled={loginMutation.isPending}>
            {loginMutation.isPending ? "Signing in…" : "Sign in"}
          </Button>
          <p className="text-center text-sm text-muted-foreground">
            No account?{" "}
            <Link href="/register" className="font-medium text-primary underline-offset-4 hover:underline">
              Create one
            </Link>
          </p>
        </form>
      </CardContent>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
