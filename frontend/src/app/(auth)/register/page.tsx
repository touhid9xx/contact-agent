"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ApiError } from "@/lib/api/client";
import { useAuth } from "@/lib/hooks/use-auth";
import { registerSchema, type RegisterFormValues } from "@/lib/schemas/auth";

export default function RegisterPage() {
  const { signUp, registerMutation } = useAuth();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { tenantId: "", email: "", password: "" },
  });

  const onSubmit = async (values: RegisterFormValues) => {
    try {
      await signUp(values);
    } catch {
      // Server/validation error surfaces from registerMutation.error below.
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Create account</CardTitle>
        <CardDescription>Register to access the contract operations dashboard.</CardDescription>
      </CardHeader>
      <CardContent>
        <form data-testid="register-form" onSubmit={handleSubmit(onSubmit)} noValidate className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="register-tenant">Tenant ID</Label>
            <Input
              id="register-tenant"
              data-testid="register-tenant"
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
            <Label htmlFor="register-email">Email</Label>
            <Input
              id="register-email"
              data-testid="register-email"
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
            <Label htmlFor="register-password">Password</Label>
            <Input
              id="register-password"
              data-testid="register-password"
              type="password"
              autoComplete="new-password"
              aria-invalid={Boolean(errors.password)}
              {...register("password")}
            />
            <p className="text-xs text-muted-foreground">
              At least 12 characters with an uppercase letter, a lowercase letter, a digit, and a
              symbol.
            </p>
            {errors.password ? (
              <p role="alert" className="text-sm text-destructive">
                {errors.password.message}
              </p>
            ) : null}
          </div>
          {registerMutation.error instanceof ApiError ? (
            <p data-testid="register-error" role="alert" className="text-sm text-destructive">
              {registerMutation.error.message}
            </p>
          ) : null}
          <Button type="submit" data-testid="register-submit" className="w-full" disabled={registerMutation.isPending}>
            {registerMutation.isPending ? "Creating account…" : "Create account"}
          </Button>
          <p className="text-center text-sm text-muted-foreground">
            Already registered?{" "}
            <Link href="/login" className="font-medium text-primary underline-offset-4 hover:underline">
              Sign in
            </Link>
          </p>
        </form>
      </CardContent>
    </Card>
  );
}
