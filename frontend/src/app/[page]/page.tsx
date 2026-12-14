"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";

type Field = {
  name: string;
  label: string;
  type?: "text" | "email" | "password" | "number" | "checkbox" | "datetime-local" | "json";
  required?: boolean;
  value?: string;
  help?: string;
};

type Operation = {
  title: string;
  method: "GET" | "POST" | "PATCH" | "DELETE";
  path: string;
  fields?: Field[];
  description?: string;
};

type PageDefinition = {
  title: string;
  introduction: string;
  operations: Operation[];
};

const now = new Date();
now.setMinutes(now.getMinutes() - now.getTimezoneOffset());
const currentTime = now.toISOString().slice(0, 16);

const definitions: Record<string, PageDefinition> = {
  dashboard: { title: "Your dashboard", introduction: "See your reports, alerts and next steps in one place.", operations: [{ title: "My reports", method: "GET", path: "/api/v1/reports/mine" }, { title: "Notifications", method: "GET", path: "/api/v1/notifications" }] },
  signup: { title: "Create your account", introduction: "Create an account to privately manage reports and potential matches.", operations: [{ title: "Sign up", method: "POST", path: "/api/v1/auth/signup", fields: [{ name: "email", label: "Email", type: "email", required: true }, { name: "password", label: "Password", type: "password", required: true, help: "Use at least 10 characters with uppercase, lowercase and a number." }, { name: "full_name", label: "Full name", required: true }, { name: "phone", label: "Phone (optional)" }, { name: "dpdp_consent", label: "I agree to the privacy notice", type: "checkbox", required: true }, { name: "marketing_consent", label: "I agree to optional product updates", type: "checkbox" }, { name: "captcha_token", label: "CAPTCHA token", required: true, value: "dev-human" }] }] },
  login: { title: "Welcome back", introduction: "Sign in securely. Session tokens remain in protected cookies, not browser storage.", operations: [{ title: "Sign in", method: "POST", path: "/api/v1/auth/login", fields: [{ name: "email", label: "Email", type: "email", required: true }, { name: "password", label: "Password", type: "password", required: true }, { name: "totp_code", label: "Authenticator code (if enabled)" }] }, { title: "Sign out", method: "POST", path: "/api/v1/auth/logout" }] },
  "verify-email": { title: "Verify your email", introduction: "Enter the one-time code sent to your email. Delivery depends on the configured email provider.", operations: [{ title: "Verify email", method: "POST", path: "/api/v1/auth/verify-email", fields: [{ name: "email", label: "Email", type: "email", required: true }, { name: "otp_code", label: "Verification code", required: true }] }] },
  mfa: { title: "Multi-factor authentication", introduction: "Set up an authenticator app and confirm its six-digit code. Admin accounts must use MFA.", operations: [{ title: "Start MFA setup", method: "POST", path: "/api/v1/auth/mfa/setup" }, { title: "Enable MFA", method: "POST", path: "/api/v1/auth/mfa/enable", fields: [{ name: "code", label: "Authenticator code", required: true }] }] },
  "report-lost": { title: "Report a lost item", introduction: "Keep exact addresses and ownership proof private. Public matching never displays them.", operations: [{ title: "Create lost report", method: "POST", path: "/api/v1/reports/lost", fields: [{ name: "category", label: "Category", required: true, help: "phone, wallet, keys, bag, documents, jewelry, pets or other" }, { name: "title", label: "Item title", required: true }, { name: "description", label: "Description", required: true }, { name: "brand", label: "Brand" }, { name: "color", label: "Color" }, { name: "lost_at", label: "When lost", type: "datetime-local", required: true, value: currentTime }, { name: "latitude", label: "Approximate latitude", type: "number", required: true }, { name: "longitude", label: "Approximate longitude", type: "number", required: true }, { name: "approx_area_name", label: "Approximate area", required: true }, { name: "private_proof", label: "Private ownership proof (JSON)", type: "json", required: true, value: "{\"custom_facts\":[]}", help: "Do not include full identity or payment-card numbers." }, { name: "captcha_token", label: "CAPTCHA token", required: true, value: "dev-human" }] }] },
  "report-found": { title: "Report a found item", introduction: "Share only a vague description publicly; exact location and inspection details remain private.", operations: [{ title: "Create found report", method: "POST", path: "/api/v1/reports/found", fields: [{ name: "category", label: "Category", required: true, help: "phone, wallet, keys, bag, documents, jewelry, pets or other" }, { name: "description", label: "Description", required: true }, { name: "color", label: "Color" }, { name: "brand", label: "Brand" }, { name: "found_at", label: "When found", type: "datetime-local", required: true, value: currentTime }, { name: "latitude", label: "Approximate latitude", type: "number", required: true }, { name: "longitude", label: "Approximate longitude", type: "number", required: true }, { name: "approx_area_name", label: "Approximate area", required: true }, { name: "held_at_type", label: "Held at (finder, police_station, security_desk, dropoff_partner)", required: true }, { name: "captcha_token", label: "CAPTCHA token", required: true, value: "dev-human" }] }] },
  matches: { title: "Potential matches", introduction: "Review match explanations. FindIt does not reveal either party’s identity or private proof here.", operations: [{ title: "My matches", method: "GET", path: "/api/v1/matches/mine" }, { title: "Refresh open matches", method: "POST", path: "/api/v1/matches/rerun" }] },
  verification: { title: "Ownership verification", introduction: "Only answer questions for an item you genuinely own. Three failed attempts trigger a 24-hour lockout.", operations: [{ title: "Start a claim", method: "POST", path: "/api/v1/claims/start", fields: [{ name: "match_id", label: "Match ID", required: true }, { name: "captcha_token", label: "CAPTCHA token", required: true, value: "dev-human" }] }, { title: "Submit verification answers", method: "POST", path: "/api/v1/claims/:claim_id/verify", fields: [{ name: "claim_id", label: "Claim ID", required: true }, { name: "answers", label: "Answers (JSON array)", type: "json", required: true, value: "[{\"question_id\":\"question-id\",\"answer\":\"your answer\"}]" }] }, { title: "Confirm finder decision", method: "POST", path: "/api/v1/claims/:claim_id/finder-confirm", fields: [{ name: "claim_id", label: "Claim ID", required: true }, { name: "confirm", label: "Confirm the claimant", type: "checkbox" }] }] },
  chat: { title: "Private chat", introduction: "Coordinate in-app after verification. Contact details remain hidden unless both people opt in.", operations: [{ title: "My chats", method: "GET", path: "/api/v1/chats/mine" }, { title: "Open a chat", method: "GET", path: "/api/v1/chats/:thread_id", fields: [{ name: "thread_id", label: "Chat ID", required: true }] }, { title: "Send a message", method: "POST", path: "/api/v1/chats/:thread_id/messages", fields: [{ name: "thread_id", label: "Chat ID", required: true }, { name: "message", label: "Message", required: true }] }] },
  handover: { title: "Safe handover", introduction: "Choose a public, well-lit location. Handover codes are one-time and expire after 24 hours.", operations: [{ title: "Safety tips and suggested locations", method: "GET", path: "/api/v1/handovers/safe-spots" }, { title: "Generate a handover code", method: "POST", path: "/api/v1/claims/:claim_id/handover/generate", fields: [{ name: "claim_id", label: "Claim ID", required: true }, { name: "recommended_spot", label: "Public meeting place", required: true }] }, { title: "Confirm returned item", method: "POST", path: "/api/v1/claims/:claim_id/handover/confirm", fields: [{ name: "claim_id", label: "Claim ID", required: true }, { name: "code", label: "Six-digit code", required: true }] }] },
  profile: { title: "Profile & privacy", introduction: "Review, export or delete your account data and update your consent preferences.", operations: [{ title: "My profile", method: "GET", path: "/api/v1/profile" }, { title: "Export my data", method: "GET", path: "/api/v1/profile/export" }, { title: "Update profile", method: "PATCH", path: "/api/v1/profile", fields: [{ name: "full_name", label: "Full name" }, { name: "phone", label: "Phone" }, { name: "marketing_consent", label: "Allow optional product updates", type: "checkbox" }] }, { title: "Delete my account", method: "DELETE", path: "/api/v1/profile" }] },
  admin: { title: "Admin & moderation", introduction: "Restricted to moderator/admin roles. Administrative actions are audited and admin access requires MFA.", operations: [{ title: "Moderation queue", method: "GET", path: "/api/v1/admin/moderation" }, { title: "Analytics", method: "GET", path: "/api/v1/admin/analytics" }, { title: "Audit log", method: "GET", path: "/api/v1/admin/audit-logs" }] },
};

function csrfCookie(): string {
  if (typeof document === "undefined") return "";
  const item = document.cookie.split("; ").find((cookie) => cookie.startsWith("findit_csrf="));
  return item ? decodeURIComponent(item.slice("findit_csrf=".length)) : "";
}

function endpointFor(operation: Operation, values: Record<string, unknown>): string {
  return operation.path.replace(/:([a-z_]+)/g, (_, key: string) => encodeURIComponent(String(values[key] ?? "")));
}

function ApiOperation({ operation }: { operation: Operation }) {
  const [result, setResult] = useState<unknown>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setResult(undefined);
    setBusy(true);
    const formData = new FormData(event.currentTarget);
    const values: Record<string, unknown> = {};
    for (const field of operation.fields ?? []) {
      const raw = formData.get(field.name);
      if (field.type === "checkbox") values[field.name] = raw === "on";
      else if (raw !== null && raw !== "") {
        if (field.type === "json") {
          try { values[field.name] = JSON.parse(String(raw)); }
          catch { setError(`${field.label} must contain valid JSON.`); setBusy(false); return; }
        } else if (field.type === "number") values[field.name] = Number(raw);
        else values[field.name] = field.type === "datetime-local" ? new Date(String(raw)).toISOString() : String(raw);
      }
    }

    try {
      const endpoint = endpointFor(operation, values);
      const payload = { ...values };
      for (const field of operation.fields ?? []) {
        if (operation.path.includes(`:${field.name}`)) delete payload[field.name];
      }
      const headers = new Headers({ Accept: "application/json" });
      if (operation.method !== "GET" && operation.method !== "DELETE") headers.set("Content-Type", "application/json");
      const csrf = csrfCookie();
      if (csrf) headers.set("X-CSRF-Token", csrf);
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}${endpoint}`, {
        method: operation.method,
        headers,
        credentials: "include",
        ...(operation.method !== "GET" && operation.method !== "DELETE" ? { body: JSON.stringify(payload) } : {}),
      });
      const body = response.status === 204 ? null : await response.json().catch(() => null);
      if (!response.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
      setResult(body ?? { status: "success" });
      if (operation.method === "DELETE") (event.currentTarget as HTMLFormElement).reset();
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }

  if (operation.method === "GET") {
    return <QueryOperation operation={operation} />;
  }

  return (
    <form className="operation-form" onSubmit={submit}>
      <h2>{operation.title}</h2>
      {operation.description && <p>{operation.description}</p>}
      {(operation.fields ?? []).filter((field) => !operation.path.includes(`:${field.name}`)).map((field) => (
        <label className={field.type === "checkbox" ? "check-field" : "field"} key={field.name}>
          {field.type === "checkbox"
            ? <><input type="checkbox" name={field.name} required={field.required} defaultChecked={field.value === "true"} />{field.label}</>
            : <>{field.label}
              {field.type === "json"
                ? <textarea name={field.name} rows={5} required={field.required} defaultValue={field.value} />
                : <input name={field.name} type={field.type ?? "text"} required={field.required} defaultValue={field.value} step={field.type === "number" ? "any" : undefined} />}
              {field.help && <small>{field.help}</small>}
            </>}
        </label>
      ))}
      <button className="button button-primary" disabled={busy}>{busy ? "Working…" : operation.title}</button>
      {error && <p className="message message-error" role="alert">{error}</p>}
      {result !== undefined && <pre className="result" aria-live="polite">{JSON.stringify(result, null, 2)}</pre>}
    </form>
  );
}

function QueryOperation({ operation }: { operation: Operation }) {
  const [result, setResult] = useState<unknown>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(!operation.fields?.length);
  const [values, setValues] = useState<Record<string, string>>({});

  const load = useCallback(async (queryValues: Record<string, string> = values) => {
    setBusy(true);
    setError("");
    try {
      const path = operation.path.replace(/:([a-z_]+)/g, (_, key: string) => encodeURIComponent(queryValues[key] ?? ""));
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}${path}`, { credentials: "include", headers: { Accept: "application/json" } });
      const body = await response.json().catch(() => null);
      if (!response.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
      setResult(body);
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "The request failed.");
    } finally {
      setBusy(false);
    }
  }, [operation.path, values]);

  useEffect(() => {
    if (operation.fields?.length) return;
    let active = true;
    async function loadInitialResults() {
      try {
        const response = await fetch(
          `${process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000"}${operation.path}`,
          { credentials: "include", headers: { Accept: "application/json" } },
        );
        const body = await response.json().catch(() => null);
        if (!response.ok) throw new Error(typeof body?.detail === "string" ? body.detail : `Request failed (${response.status}).`);
        if (active) setResult(body);
      } catch (requestError) {
        if (active) setError(requestError instanceof Error ? requestError.message : "The request failed.");
      } finally {
        if (active) setBusy(false);
      }
    }
    void loadInitialResults();
    return () => { active = false; };
  }, [operation.fields, operation.path]);
  return (
    <section className="operation-form">
      <h2>{operation.title}</h2>
      {operation.fields?.length ? (
        <form onSubmit={(event) => {
          event.preventDefault();
          const form = new FormData(event.currentTarget);
          const inputValues: Record<string, string> = {};
          for (const field of operation.fields ?? []) inputValues[field.name] = String(form.get(field.name) ?? "");
          setValues(inputValues);
          void load(inputValues);
        }}>
          {(operation.fields ?? []).map((field) => (
            <label className="field" key={field.name}>
              {field.label}
              <input name={field.name} required={field.required} onChange={(event) => setValues({ ...values, [field.name]: event.target.value })} />
            </label>
          ))}
          <button className="button button-secondary" disabled={busy}>Load</button>
        </form>
      ) : null}
      {error && <p className="message message-error" role="alert">{error}</p>}
      {result !== undefined && <pre className="result">{JSON.stringify(result, null, 2)}</pre>}
      {!result && !error && <p className="muted">{busy ? "Loading…" : "No results yet."}</p>}
      {!operation.fields?.length && <button className="button button-secondary" onClick={() => void load({})} disabled={busy}>Refresh</button>}
    </section>
  );
}

export default function FeaturePage() {
  const params = useParams<{ page: string }>();
  const definition = definitions[params.page];

  useEffect(() => {
    const apiBase = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
    void fetch(`${apiBase}/api/v1/auth/csrf`, { credentials: "include" }).catch(() => undefined);
  }, []);

  if (!definition) {
    return <section className="card"><h1>Page not found</h1><p>Choose an option from the navigation to continue.</p></section>;
  }
  return (
    <section className="feature-page">
      <div className="page-heading"><p className="eyebrow">FindIt workspace</p><h1>{definition.title}</h1><p>{definition.introduction}</p></div>
      <div className="operation-grid">
        {definition.operations.map((operation) => <ApiOperation key={`${operation.method}:${operation.path}`} operation={operation} />)}
      </div>
    </section>
  );
}
