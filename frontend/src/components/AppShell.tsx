"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Menu, ShieldCheck, X } from "lucide-react";
import { apiRequest, UserSummary } from "@/lib/api";
import {
  getStoredLanguage,
  LANG_OPTIONS,
  setStoredLanguage,
  SupportedLang,
  t,
} from "@/lib/i18n";

const NAV_LINKS = [
  { href: "/search", key: "nav.search" },
  { href: "/venues", key: "nav.venues" },
  { href: "/dashboard", key: "nav.dashboard" },
  { href: "/report-lost", key: "nav.reportLost" },
  { href: "/report-found", key: "nav.reportFound" },
  { href: "/matches", key: "nav.matches" },
  { href: "/notifications", key: "nav.notifications" },
  { href: "/verification", key: "nav.claim" },
  { href: "/chat", key: "nav.chat" },
  { href: "/handover", key: "nav.handover" },
  { href: "/profile", key: "nav.profile" },
  { href: "/admin", key: "nav.admin" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [menuOpen, setMenuOpen] = useState(false);
  const [user, setUser] = useState<UserSummary | null>(null);
  const [lang, setLang] = useState<SupportedLang>("en");

  useEffect(() => {
    const id = window.requestAnimationFrame(() => {
      setLang(getStoredLanguage());
    });
    return () => window.cancelAnimationFrame(id);
  }, []);

  useEffect(() => {
    let active = true;
    apiRequest<UserSummary>("/api/v1/auth/me")
      .then((u) => {
        if (active) {
          setUser(u);
          if (u.preferred_language && (u.preferred_language === "en" || u.preferred_language === "kn" || u.preferred_language === "hi")) {
            setLang(u.preferred_language);
            setStoredLanguage(u.preferred_language);
          }
        }
      })
      .catch(() => {
        if (active) setUser(null);
      });
    return () => {
      active = false;
    };
  }, [pathname]);

  function handleLanguageChange(nextLang: SupportedLang) {
    setLang(nextLang);
    setStoredLanguage(nextLang);
    if (user) {
      apiRequest("/api/v1/auth/language", {
        method: "PATCH",
        body: JSON.stringify({ preferred_language: nextLang }),
      }).catch(() => {
        // ignore network error; local preference already saved
      });
    }
  }

  async function handleLogout() {
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    setUser(null);
    setMenuOpen(false);
    router.push("/");
  }

  return (
    <div className="flex min-h-screen flex-col bg-slate-50 text-slate-900">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-2 focus:top-2 focus:z-50 focus:rounded-lg focus:bg-emerald-700 focus:px-3 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
      >
        Skip to content
      </a>

      {process.env.NEXT_PUBLIC_STAGING_BANNER === "true" ? (
        <div
          role="status"
          className="bg-amber-100 px-4 py-2 text-center text-xs font-semibold text-amber-950"
        >
          Demo / Staging environment — do not enter real personal data.
        </div>
      ) : null}

      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-2 px-4 py-3 sm:px-6">
          <Link
            href="/"
            className="flex shrink-0 items-center gap-2 text-lg font-extrabold tracking-tight text-slate-900"
          >
            <ShieldCheck className="h-6 w-6 text-emerald-700" aria-hidden="true" />
            <span>
              FindIt<span className="text-emerald-700">.</span>
            </span>
          </Link>

          <nav
            aria-label="Primary navigation"
            className="hidden min-w-0 flex-wrap items-center justify-center gap-0.5 lg:flex"
          >
            {NAV_LINKS.map((item) => {
              const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`whitespace-nowrap rounded-lg px-2 py-1 text-xs font-semibold transition ${
                    active
                      ? "bg-emerald-50 text-emerald-800"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  {t(lang, item.key)}
                </Link>
              );
            })}
            {user && (user.role === "police" || user.role === "admin") ? (
              <Link
                href="/police"
                className={`whitespace-nowrap rounded-lg px-2 py-1 text-xs font-semibold transition ${
                  pathname.startsWith("/police")
                    ? "bg-emerald-50 text-emerald-800"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                PoliceLink
              </Link>
            ) : null}
          </nav>

          <div className="hidden shrink-0 items-center gap-2 lg:flex">
            <label htmlFor="lang-select-desktop" className="sr-only">
              Language
            </label>
            <select
              id="lang-select-desktop"
              value={lang}
              onChange={(e) => handleLanguageChange(e.target.value as SupportedLang)}
              className="rounded-lg border border-slate-200 bg-white px-1.5 py-1 text-xs font-semibold text-slate-700"
            >
              {LANG_OPTIONS.map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {opt.label}
                </option>
              ))}
            </select>
            {user ? (
              <>
                <span className="text-xs font-medium text-slate-600">{user.full_name}</span>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                >
                  {t(lang, "auth.signOut")}
                </button>
              </>
            ) : (
              <>
                <Link
                  href="/login"
                  className="rounded-lg px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-100"
                >
                  {t(lang, "auth.signIn")}
                </Link>
                <Link
                  href="/signup"
                  className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-emerald-800"
                >
                  {t(lang, "auth.signUp")}
                </Link>
              </>
            )}
          </div>

          <button
            type="button"
            aria-label={menuOpen ? "Close menu" : "Open menu"}
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen((o) => !o)}
            className="inline-flex items-center justify-center rounded-lg border border-slate-200 p-2 text-slate-700 hover:bg-slate-100 lg:hidden"
          >
            {menuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>

        {menuOpen ? (
          <nav
            aria-label="Mobile navigation"
            className="border-t border-slate-200 bg-white px-4 py-3 lg:hidden"
          >
            <div className="grid grid-cols-2 gap-1.5">
              {NAV_LINKS.map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={() => setMenuOpen(false)}
                  className={`rounded-lg px-3 py-2 text-sm font-semibold ${
                    pathname === item.href
                      ? "bg-emerald-50 text-emerald-800"
                      : "text-slate-700 hover:bg-slate-100"
                  }`}
                >
                  {t(lang, item.key)}
                </Link>
              ))}
            </div>
            <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-3">
              <label htmlFor="lang-select-mobile" className="text-xs font-semibold text-slate-600">
                Language:
              </label>
              <select
                id="lang-select-mobile"
                value={lang}
                onChange={(e) => handleLanguageChange(e.target.value as SupportedLang)}
                className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs font-semibold text-slate-700"
              >
                {LANG_OPTIONS.map((opt) => (
                  <option key={opt.code} value={opt.code}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="mt-3 flex gap-2 border-t border-slate-100 pt-3">
              {user ? (
                <button
                  type="button"
                  onClick={handleLogout}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-700"
                >
                  {t(lang, "auth.signOut")} ({user.full_name})
                </button>
              ) : (
                <>
                  <Link
                    href="/login"
                    onClick={() => setMenuOpen(false)}
                    className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-center text-sm font-semibold text-slate-700"
                  >
                    {t(lang, "auth.signIn")}
                  </Link>
                  <Link
                    href="/signup"
                    onClick={() => setMenuOpen(false)}
                    className="flex-1 rounded-lg bg-emerald-700 px-3 py-2 text-center text-sm font-semibold text-white"
                  >
                    {t(lang, "auth.signUp")}
                  </Link>
                </>
              )}
            </div>
          </nav>
        ) : null}
      </header>

      <main id="main-content" className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 sm:py-8">
        {children}
      </main>

      <footer className="border-t border-slate-200 bg-white px-4 py-5 text-center text-xs text-slate-600">
        <p>
          FindIt Lost &amp; Found · Launching in Bengaluru, Karnataka, India · Keep proof private
          and hand over items at a verified venue or safe public meeting point.
        </p>
        <p className="mt-1.5 flex items-center justify-center gap-4">
          <Link href="/help" className="font-semibold text-emerald-700 hover:underline">
            Help &amp; FAQ
          </Link>
          <Link href="/safety" className="font-semibold text-emerald-700 hover:underline">
            Safety Tips
          </Link>
          <Link href="/privacy" className="font-semibold text-emerald-700 hover:underline">
            Privacy Notice
          </Link>
          <Link href="/terms" className="font-semibold text-emerald-700 hover:underline">
            Terms of Use
          </Link>
        </p>
      </footer>
    </div>
  );
}
