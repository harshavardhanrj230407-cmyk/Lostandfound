import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { expect, Page, test } from "@playwright/test";

const SCREENSHOT_DIR = path.resolve(__dirname, "../../docs/screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

const DEMO_PASSWORD = process.env.FINDIT_DEMO_PASSWORD || "FindItDemo!2026";
const DEMO_ADMIN_TOTP_SECRET = "JBSWY3DPEHPK3PXP";

function generateTotp(base32Secret: string): string {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  let bits = "";
  for (const ch of base32Secret.toUpperCase().replace(/=+$/, "")) {
    const val = alphabet.indexOf(ch);
    if (val >= 0) bits += val.toString(2).padStart(5, "0");
  }
  const bytes: number[] = [];
  for (let i = 0; i + 8 <= bits.length; i += 8) {
    bytes.push(Number.parseInt(bits.slice(i, i + 8), 2));
  }
  const key = Buffer.from(bytes);
  const counter = Math.floor(Date.now() / 1000 / 30);
  const buf = Buffer.alloc(8);
  buf.writeUInt32BE(Math.floor(counter / 0x100000000), 0);
  buf.writeUInt32BE(counter & 0xffffffff, 4);
  const hmac = crypto.createHmac("sha1", key).update(buf).digest();
  const offset = hmac[hmac.length - 1] & 0x0f;
  const code =
    ((hmac[offset] & 0x7f) << 24) |
    ((hmac[offset + 1] & 0xff) << 16) |
    ((hmac[offset + 2] & 0xff) << 8) |
    (hmac[offset + 3] & 0xff);
  return String(code % 1_000_000).padStart(6, "0");
}

function shotPath(name: string, isMobile: boolean): string {
  const base = isMobile ? name.replace(/\.png$/, "_mobile.png") : name;
  return path.join(SCREENSHOT_DIR, base);
}

async function assertNoHorizontalOverflow(page: Page) {
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(2);
}

async function assertNoTokensInStorage(page: Page) {
  const keys = await page.evaluate(() => ({
    local: Object.keys(window.localStorage),
    session: Object.keys(window.sessionStorage),
    localVals: Object.values(window.localStorage).join(" "),
    sessionVals: Object.values(window.sessionStorage).join(" "),
  }));
  const joined = `${keys.local.join(" ")} ${keys.session.join(" ")} ${keys.localVals} ${keys.sessionVals}`;
  expect(joined.toLowerCase()).not.toContain("access_token");
  expect(joined.toLowerCase()).not.toContain("refresh_token");
  expect(joined).not.toMatch(/eyJ[A-Za-z0-9_-]{10,}\./);
}

async function loginAs(page: Page, email: string, password: string, totpCode?: string) {
  await page.goto("/login");
  await page.locator("#login-email").fill(email);
  await page.locator("#login-password").fill(password);
  if (totpCode) {
    await page.locator("#login-totp").fill(totpCode);
  }
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 15_000 });
}

test.describe("FindIt KSIT Campus E2E", () => {
  test("T1-T10 full campus workflow, accessibility, storage safety & screenshots", async ({
    page,
  }, testInfo) => {
    const isMobile = testInfo.project.name === "mobile";
    const suffix = `${isMobile ? "m" : "d"}-${Date.now()}`;
    const newUserEmail = `e2e.${suffix}@example.test`;

    // ------------------------------------------------------------------
    // 1. Register & email verification (T1) + login screenshot (Fig 7.3)
    // ------------------------------------------------------------------
    await page.goto("/signup");
    await assertNoHorizontalOverflow(page);
    await page.locator("#signup-name").fill("E2E Campus Student");
    await page.locator("#signup-email").fill(newUserEmail);
    await page.locator("#signup-phone").fill("+919000000099");
    await page.locator("#signup-password").fill("StrongPass!2026");
    await page.locator('input[type="checkbox"]').check();
    await page.getByRole("button", { name: "Create account" }).click();
    await expect(page.getByRole("heading", { name: "Verify your email" })).toBeVisible();
    await page.getByRole("button", { name: "Verify email" }).click();
    await expect(page.getByText(/verified/i).first()).toBeVisible();

    await page.goto("/login");
    await assertNoHorizontalOverflow(page);
    await page.screenshot({ path: shotPath("fig_7_3_register_login.png", isMobile), fullPage: true });

    // Keyboard navigation reaches email, password, TOTP, and submit button
    await page.locator("#login-email").focus();
    await page.keyboard.press("Tab");
    await expect(page.locator("#login-password")).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.locator("#login-totp")).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Sign in" })).toBeFocused();

    await loginAs(page, newUserEmail, "StrongPass!2026");
    await expect(page).toHaveURL(/\/dashboard/);
    await assertNoTokensInStorage(page);
    await assertNoHorizontalOverflow(page);

    // ------------------------------------------------------------------
    // 2. Normal user denied admin dashboard (T10)
    // ------------------------------------------------------------------
    await page.goto("/admin");
    await expect(page.getByRole("heading", { name: "Access denied" })).toBeVisible();

    // ------------------------------------------------------------------
    // 3. Required field empty rejected (T3) & submit Lost report (T2) + Fig 7.4
    // ------------------------------------------------------------------
    await page.goto("/report-lost");
    await assertNoHorizontalOverflow(page);
    await page.getByRole("button", { name: "Submit Lost Report" }).click();
    await expect(
      page.getByRole("alert").filter({ hasText: /title|description/i }),
    ).toBeVisible();

    const reportTitle = `Blue Scientific Calculator ${suffix}`;
    await page.locator("#lost-cat").selectOption("other");
    await page.locator("#lost-loc").selectOption("ksit-library");
    await page.locator("#lost-title").fill(reportTitle);
    await page
      .locator("#lost-desc")
      .fill("Blue Casio scientific calculator left on second floor reading table.");
    await page.locator("#lost-color").fill("Blue");
    await page.locator("#proof-contents").fill("Label with room 204");
    await page.locator("#proof-serial").fill("7C91");
    await page.screenshot({ path: shotPath("fig_7_4_report_submission.png", isMobile), fullPage: true });
    await page.getByRole("button", { name: "Submit Lost Report" }).click();
    await expect(page.getByText(/Submitted\/Pending Review/i).first()).toBeVisible();

    const historyHref = await page.getByRole("link", { name: /View status history/i }).getAttribute("href");
    expect(historyHref).toMatch(/^\/reports\/lost\//);

    // Log out student via button
    if (isMobile) {
      await page.getByRole("button", { name: /Open menu/i }).click();
    }
    await page.getByRole("button", { name: /Sign out/i }).click();
    await expect(page).toHaveURL("/");

    // ------------------------------------------------------------------
    // 4. Admin logs in with MFA, approves report (T4) + Fig 7.8
    // ------------------------------------------------------------------
    await loginAs(page, "admin@example.test", DEMO_PASSWORD, generateTotp(DEMO_ADMIN_TOTP_SECRET));
    await expect(page).toHaveURL(/\/admin/);
    await assertNoHorizontalOverflow(page);
    await expect(page.getByText(reportTitle)).toBeVisible();
    await page.screenshot({ path: shotPath("fig_7_8_admin_dashboard.png", isMobile), fullPage: true });

    const card = page.locator("article", { hasText: reportTitle });
    await card.getByRole("button", { name: /Approve & Publish/i }).click();
    await expect(page.getByText(/approved & published/i)).toBeVisible();

    // ------------------------------------------------------------------
    // 5. Public search with keyword, category, and campus-area filters (T5) + Fig 7.5
    // ------------------------------------------------------------------
    await page.goto("/search");
    await assertNoHorizontalOverflow(page);
    await page.getByRole("button", { name: "Lost items" }).click();
    await page.locator("#search-q").fill("Calculator");
    await page.locator("#search-cat").selectOption("other");
    await page.locator("#search-area").selectOption("Library");
    await page.getByRole("button", { name: "Filter" }).click();
    await expect(page.getByText(reportTitle)).toBeVisible();
    await page.screenshot({ path: shotPath("fig_7_5_search_filters.png", isMobile), fullPage: true });

    // Status history screenshot (Fig 7.9)
    await page.goto(historyHref!);
    await assertNoHorizontalOverflow(page);
    await expect(page.getByText("Approved/Published").first()).toBeVisible();
    await page.screenshot({ path: shotPath("fig_7_9_status_history.png", isMobile), fullPage: true });

    // ------------------------------------------------------------------
    // 6. Seeded student checks Possible Match (T6, Fig 7.6) & Claim flow (T7, Fig 7.7)
    // ------------------------------------------------------------------
    if (isMobile) {
      await page.getByRole("button", { name: /Open menu/i }).click();
    }
    await page.getByRole("button", { name: /Sign out/i }).click();

    await loginAs(page, "student@example.test", DEMO_PASSWORD);
    await page.goto("/matches");
    await assertNoHorizontalOverflow(page);
    await expect(page.getByText(/match lead/i).first()).toBeVisible();
    await expect(page.getByText("staff@example.test")).toHaveCount(0);
    await page.screenshot({ path: shotPath("fig_7_6_possible_match.png", isMobile), fullPage: true });

    const matchCard = isMobile
      ? page.locator("article").first()
      : page.locator("article", { hasText: /Black bag found near Library/i });
    await matchCard.getByRole("button", { name: /Start Claim & Verification/i }).click();
    await expect(page).toHaveURL(/\/verification\?claimId=/);
    await expect(page.getByText(/Attempts remaining:/i)).toBeVisible();
    await assertNoHorizontalOverflow(page);
    await page.screenshot({ path: shotPath("fig_7_7_claim_form.png", isMobile), fullPage: true });

    // Only run destructive decline/approve/handover assertions on desktop pass to keep seeded claim clean for mobile screenshots
    if (!isMobile) {
      // Submit correct answers matching the seeded Library Black Backpack
      const qInputs = page.locator('form input[id^="q-"]');
      const qCount = await qInputs.count();
      expect(qCount).toBeGreaterThanOrEqual(2);
      for (let i = 0; i < qCount; i++) {
        const inp = qInputs.nth(i);
        const id = (await inp.getAttribute("id")) || "";
        if (id.includes("contents")) {
          await inp.fill("Blue notebook and Type-C charger inside");
        } else if (id.includes("marks")) {
          await inp.fill("Tiny tear on left strap and red keychain on front zipper");
        } else if (id.includes("fact")) {
          await inp.fill("Red keychain attached to zipper");
        } else if (id.includes("inspection")) {
          await inp.fill("Blue notebook and Type-C charger inside");
        } else {
          await inp.fill("Wildcraft Black backpack");
        }
      }
      await page.getByRole("button", { name: /Submit ownership answers/i }).click();
      await expect(page.getByText(/Verification passed/i)).toBeVisible();

      // Admin logs in, declines claim with reason (T8), then approves & records handover (T9)
      await page.getByRole("button", { name: /Sign out/i }).click();
      await loginAs(page, "admin@example.test", DEMO_PASSWORD, generateTotp(DEMO_ADMIN_TOTP_SECRET));
      await page.getByRole("tab", { name: /Claims/i }).click();
      const claimCard = page.locator("article", { hasText: /Black backpack/i }).first();
      await claimCard.locator('input[placeholder*="Recorded reason"]').fill("Need clearer ID check.");
      await claimCard.getByRole("button", { name: /Decline/i }).click();
      await expect(page.getByText(/returned to Approved\/Published/i)).toBeVisible();

      await claimCard.locator('input[placeholder*="Recorded reason"]').fill("Verified at main gate desk.");
      await claimCard.getByRole("button", { name: /Approve claim/i }).click();
      await expect(page.getByText(/Claim approved/i)).toBeVisible();

      await claimCard.getByRole("button", { name: /Record handover/i }).click();
      await expect(page.getByText(/Returned to Owner\/Closed/i).first()).toBeVisible();
    }
  });
});
