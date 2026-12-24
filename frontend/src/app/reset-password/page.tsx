"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { apiRequest, ApiError } from "@/lib/api";
import { ErrorBanner, PageHeader, SuccessBanner } from "@/components/ui";

function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const [token, setToken] = useState(searchParams.get("token") ?? "");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    if (!token.trim() || newPassword.length < 10) {
      setError("Enter a valid reset token and a new password of at least 10 characters.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiRequest<{ message: string }>("/api/v1/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({ token: token.trim(), new_password: newPassword }),
      });
      setMessage(res.message);
      setNewPassword("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not reset password.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="card space-y-4" noValidate>
      {error ? <ErrorBanner message={error} /> : null}
      {message ? <SuccessBanner message={message} /> : null}

      <div>
        <label htmlFor="reset-token" className="label">
          Reset token
        </label>
        <input
          id="reset-token"
          type="text"
          required
          className="input font-mono text-xs"
          value={token}
          onChange={(e) => setToken(e.target.value)}
        />
      </div>

      <div>
        <label htmlFor="reset-password" className="label">
          New password (minimum 10 characters)
        </label>
        <input
          id="reset-password"
          type="password"
          autoComplete="new-password"
          required
          className="input"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
        />
      </div>

      <button type="submit" disabled={loading} className="btn-primary w-full">
        {loading ? "Updating..." : "Update password"}
      </button>

      <p className="text-center text-xs text-slate-600">
        <Link href="/login" className="font-semibold text-emerald-700 hover:underline">
          Return to Sign in
        </Link>
      </p>
    </form>
  );
}

export default function ResetPasswordPage() {
  return (
    <div className="mx-auto max-w-md">
      <PageHeader
        eyebrow="Account recovery"
        title="Set a new password"
        description="Resetting your password revokes all active sessions for your account."
      />
      <Suspense fallback={<div className="card text-sm text-slate-500">Loading...</div>}>
        <ResetPasswordForm />
      </Suspense>
    </div>
  );
}
