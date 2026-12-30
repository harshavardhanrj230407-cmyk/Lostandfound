"use client";

import { useState } from "react";
import Link from "next/link";
import { apiRequest, ApiError } from "@/lib/api";
import { ErrorBanner, PageHeader, SuccessBanner } from "@/components/ui";
import { CaptchaWidget } from "@/components/CaptchaWidget";

export default function GuestFoundPage() {
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [category, setCategory] = useState("wallet");
  const [description, setDescription] = useState("");
  const [color, setColor] = useState("");
  const [areaName, setAreaName] = useState("Jayanagar");
  const [heldDetails, setHeldDetails] = useState("");
  const [captchaToken, setCaptchaToken] = useState("dev-captcha-token");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [refCode, setRefCode] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [verifying, setVerifying] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    if (!email.trim() || description.trim().length < 10) {
      setError("Enter a valid contact email and a description of at least 10 characters.");
      return;
    }
    setLoading(true);
    try {
      const res = await apiRequest<{
        reference_code: string;
        message: string;
        debug_guest_otp?: string;
      }>("/api/v1/reports/found/guest", {
        method: "POST",
        body: JSON.stringify({
          contact_email: email.trim(),
          contact_phone: phone.trim() || undefined,
          category,
          description: description.trim(),
          color: color.trim() || undefined,
          found_at: new Date().toISOString(),
          latitude: 12.925,
          longitude: 77.5938,
          approx_area_name: areaName.trim() || "Bengaluru",
          held_at_type: "finder",
          held_at_details: heldDetails.trim() || undefined,
          captcha_token: captchaToken.trim() || "dev-captcha-token",
        }),
      });
      setRefCode(res.reference_code);
      if (res.debug_guest_otp) setOtpCode(res.debug_guest_otp);
      setSuccess(`${res.message} Reference: ${res.reference_code}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit guest found report.");
    } finally {
      setLoading(false);
    }
  }

  async function onVerifyOtp(e: React.FormEvent) {
    e.preventDefault();
    if (!refCode || !otpCode.trim()) return;
    setError(null);
    setSuccess(null);
    setVerifying(true);
    try {
      const res = await apiRequest<{ message: string; status: string }>(
        "/api/v1/reports/found/guest/verify",
        {
          method: "POST",
          body: JSON.stringify({ reference_code: refCode, otp_code: otpCode.trim() }),
        },
      );
      setSuccess(`${res.message} (Status: ${res.status})`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid verification code.");
    } finally {
      setVerifying(false);
    }
  }

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <PageHeader
        eyebrow="Guest Found Report"
        title="Report a Found Item Without an Account"
        description="Found reports are stored privately and never listed publicly. Your contact details stay encrypted and are verified by a 6-digit email code."
        actions={
          <Link href="/report-found" className="btn-secondary">
            Signed-in form
          </Link>
        }
      />

      {error ? <ErrorBanner message={error} /> : null}
      {success ? <SuccessBanner message={success} /> : null}

      {!refCode ? (
        <form onSubmit={onSubmit} className="card space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="guest-email" className="label">
                Contact email
              </label>
              <input
                id="guest-email"
                type="email"
                required
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="guest-phone" className="label">
                Phone (optional, encrypted)
              </label>
              <input
                id="guest-phone"
                type="tel"
                className="input"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
              />
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="guest-cat" className="label">
                Category
              </label>
              <select
                id="guest-cat"
                className="input"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                <option value="wallet">Wallet & Cards</option>
                <option value="phone">Phone & Electronics</option>
                <option value="keys">Keys</option>
                <option value="bag">Bag & Backpack</option>
                <option value="documents">Documents & ID</option>
                <option value="jewelry">Jewelry & Watches</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div>
              <label htmlFor="guest-color" className="label">
                Color
              </label>
              <input
                id="guest-color"
                className="input"
                value={color}
                onChange={(e) => setColor(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="guest-area" className="label">
                Area / Locality
              </label>
              <input
                id="guest-area"
                className="input"
                value={areaName}
                onChange={(e) => setAreaName(e.target.value)}
              />
            </div>
          </div>
          <div>
            <label htmlFor="guest-desc" className="label">
              Item description (minimum 10 characters)
            </label>
            <textarea
              id="guest-desc"
              rows={3}
              required
              className="input"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </div>
          <div>
            <label htmlFor="guest-held" className="label">
              Where it is held (encrypted, optional)
            </label>
            <input
              id="guest-held"
              className="input"
              value={heldDetails}
              onChange={(e) => setHeldDetails(e.target.value)}
            />
          </div>
          <CaptchaWidget inputId="guest-captcha" value={captchaToken} onChange={setCaptchaToken} />
          <button type="submit" disabled={loading} className="btn-primary w-full">
            {loading ? "Submitting..." : "Submit guest found report"}
          </button>
        </form>
      ) : (
        <form onSubmit={onVerifyOtp} className="card space-y-4">
          <h2 className="text-base font-bold text-slate-900">
            Verify Contact Code ({refCode})
          </h2>
          <div>
            <label htmlFor="guest-otp" className="label">
              6-digit verification code
            </label>
            <input
              id="guest-otp"
              className="input font-mono"
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value)}
            />
          </div>
          <button type="submit" disabled={verifying} className="btn-primary w-full">
            {verifying ? "Verifying..." : "Verify guest report"}
          </button>
        </form>
      )}
    </div>
  );
}
