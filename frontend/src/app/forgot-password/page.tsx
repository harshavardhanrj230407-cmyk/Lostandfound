"use client";

import { useState } from "react";
import Link from "next/link";
import { apiRequest, ApiError } from "@/lib/api";
import { ErrorBanner, PageHeader, SuccessBanner } from "@/components/ui";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [debugToken, setDebugToken] = useState<string | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setDebugToken(null);
    if (!email.trim()) {
      setError("Please enter your email address.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiRequest<{ message: string; debug_reset_token?: string }>(
        "/api/v1/auth/forgot-password",
        {
          method: "POST",
          body: JSON.stringify({ email: email.trim() }),
        },
      );
      setMessage(res.message);
      if (res.debug_reset_token) setDebugToken(res.debug_reset_token);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not process request.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-md">
      <PageHeader
        eyebrow="Account recovery"
        title="Reset your password"
        description="Enter your registered email address. If an active account exists, we will send a single-use reset token."
      />
      <form onSubmit={onSubmit} className="card space-y-4" noValidate>
        {error ? <ErrorBanner message={error} /> : null}
        {message ? <SuccessBanner message={message} /> : null}
        {debugToken ? (
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            Dev token:{" "}
            <Link
              href={`/reset-password?token=${encodeURIComponent(debugToken)}`}
              className="font-mono font-semibold underline"
            >
              {debugToken}
            </Link>
          </div>
        ) : null}

        <div>
          <label htmlFor="forgot-email" className="label">
            Email address
          </label>
          <input
            id="forgot-email"
            type="email"
            autoComplete="email"
            required
            className="input"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.test"
          />
        </div>

        <button type="submit" disabled={loading} className="btn-primary w-full">
          {loading ? "Sending..." : "Send reset instructions"}
        </button>

        <p className="text-center text-xs text-slate-600">
          Already have a token?{" "}
          <Link href="/reset-password" className="font-semibold text-emerald-700 hover:underline">
            Enter reset token
          </Link>
        </p>
        <p className="text-center text-xs text-slate-600">
          <Link href="/login" className="font-semibold text-slate-700 hover:underline">
            Back to Sign in
          </Link>
        </p>
      </form>
    </div>
  );
}
