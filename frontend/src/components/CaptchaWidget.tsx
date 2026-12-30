"use client";

import { useEffect, useRef } from "react";

declare global {
  interface Window {
    turnstile?: {
      render: (
        el: HTMLElement,
        opts: {
          sitekey: string;
          callback: (token: string) => void;
          "expired-callback"?: () => void;
          "error-callback"?: () => void;
        },
      ) => string;
      remove?: (id: string) => void;
    };
  }
}

interface CaptchaWidgetProps {
  inputId: string;
  value: string;
  onChange: (token: string) => void;
}

export function CaptchaWidget({ inputId, value, onChange }: CaptchaWidgetProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const provider = process.env.NEXT_PUBLIC_CAPTCHA_PROVIDER ?? "dev";
  const siteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY ?? "";
  const useTurnstile = provider === "turnstile" && Boolean(siteKey);

  useEffect(() => {
    if (!useTurnstile) return;
    let widgetId: string | null = null;
    let cancelled = false;

    const renderWidget = () => {
      if (cancelled || !containerRef.current || !window.turnstile) return;
      widgetId = window.turnstile.render(containerRef.current, {
        sitekey: siteKey,
        callback: (token) => onChange(token),
        "expired-callback": () => onChange(""),
        "error-callback": () => onChange(""),
      });
    };

    if (window.turnstile) {
      renderWidget();
    } else {
      const existing = document.querySelector<HTMLScriptElement>(
        'script[src*="challenges.cloudflare.com/turnstile"]',
      );
      if (existing) {
        existing.addEventListener("load", renderWidget);
      } else {
        const script = document.createElement("script");
        script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
        script.async = true;
        script.defer = true;
        script.addEventListener("load", renderWidget);
        document.head.appendChild(script);
      }
    }

    return () => {
      cancelled = true;
      if (widgetId && window.turnstile?.remove) {
        window.turnstile.remove(widgetId);
      }
    };
  }, [useTurnstile, siteKey, onChange]);

  if (useTurnstile) {
    return (
      <div>
        <span className="label">Verification challenge</span>
        <div ref={containerRef} className="mt-1 min-h-[65px]" />
      </div>
    );
  }

  return (
    <div>
      <label htmlFor={inputId} className="label">
        CAPTCHA token (dev mode)
      </label>
      <input
        id={inputId}
        className="input"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}
