"use client";

import { useState } from "react";
import { apiRequest, ApiError } from "@/lib/api";
import { ErrorBanner, PageHeader } from "@/components/ui";

interface AssistantResponse {
  answer: string;
  sources: { id: string; title: string }[];
  injection_blocked: boolean;
  advisory_only: boolean;
  can_approve_claims: boolean;
}

export default function AssistantPage() {
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<AssistantResponse | null>(null);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (query.trim().length < 3) {
      setError("Please enter a question (at least 3 characters).");
      return;
    }
    setLoading(true);
    try {
      const res = await apiRequest<AssistantResponse>("/api/v1/assistant/ask", {
        method: "POST",
        body: JSON.stringify({ query: query.trim() }),
      });
      setResult(res);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Sign in to ask the FindIt Recovery Assistant.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        eyebrow="RAG Recovery Assistant"
        title="Policy & Recovery Guidance"
        description="Ask about reporting, MatchMind match explanations, ownership verification, PoliceLink routing, SafeCustody, or privacy. This assistant retrieves public policy docs only and cannot approve claims or override police decisions."
      />

      <form onSubmit={onSubmit} className="card space-y-4">
        {error ? <ErrorBanner message={error} /> : null}
        <div>
          <label htmlFor="assistant-query" className="label">
            Your question
          </label>
          <input
            id="assistant-query"
            className="input"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="e.g., How does PoliceLink routing work?"
          />
        </div>
        <button type="submit" disabled={loading} className="btn-primary w-full">
          {loading ? "Searching policy docs..." : "Ask assistant"}
        </button>
      </form>

      {result ? (
        <div className="card space-y-3">
          <p className="text-sm leading-relaxed text-slate-800">{result.answer}</p>
          {result.sources.length > 0 ? (
            <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-3">
              {result.sources.map((s) => (
                <span
                  key={s.id}
                  className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-800"
                >
                  {s.title}
                </span>
              ))}
            </div>
          ) : null}
          <p className="text-[11px] text-slate-500">
            Advisory only · Cannot approve claims or access private records.
          </p>
        </div>
      ) : null}
    </div>
  );
}
