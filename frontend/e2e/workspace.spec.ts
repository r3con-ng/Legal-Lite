import { expect, type Page, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { setTimeout as displayFor } from "node:timers/promises";

const artifactDir = process.env.DEMO_ARTIFACT_DIR;
const sample = path.resolve("../sample_docs/rental-agreement.pdf");
const pauseRecording = (ms = 4200) => process.env.PACE_DEMO ? displayFor(ms) : Promise.resolve();

async function capture(page: Page, name: string, fullPage = false) {
  if (!artifactDir) return;
  await mkdir(artifactDir, { recursive: true });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(artifactDir, name), caret: "initial", fullPage });
}

test("public landing explains the project before opening a separate workspace", async ({ page }) => {
  const requests: string[] = [];
  await page.route("**/api/v1/**", (route) => { requests.push(route.request().url()); return route.abort(); });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Read between the legal lines." })).toBeVisible();
  await expect(page.getByLabel("Rental agreement file")).toHaveCount(0);
  await page.getByRole("navigation", { name: "About Legal Lite" }).getByRole("link", { name: "How it works" }).click();
  await expect(page).toHaveURL(/\/#how-it-works$/);
  await expect(page.getByRole("heading", { name: "From file to review." })).toBeInViewport();
  expect(requests).toEqual([]);

  await page.getByRole("banner").getByRole("link", { name: "Open workspace" }).click();
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByRole("heading", { name: "Review an agreement." })).toBeVisible();
  await capture(page, "upload.png");
  await page.getByRole("button", { name: "My documents" }).click();
  await expect(page).toHaveURL(/\/workspace\?view=documents$/);
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Review an agreement." })).toBeVisible();
  await page.getByRole("link", { name: "Legal Lite", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByRole("heading", { name: "Review an agreement." })).toBeVisible();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const signIn = page.getByRole("dialog", { name: "Sign in to Legal Lite" });
  await expect(signIn).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page).toHaveURL(/\/workspace$/);
});

test("offline sample shows original text, Hindi, flagged clauses, and prepared answers", async ({ page }) => {
  const requests: string[] = [];
  await page.route("**/api/v1/**", (route) => { requests.push(route.request().url()); return route.abort(); });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Read between the legal lines." })).toBeVisible();
  await capture(page, "landing.png");
  await pauseRecording();
  await page.getByRole("link", { name: "Try a sample", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace\?document=sample$/);
  await expect(page.getByText("OFFLINE SAMPLE", { exact: true })).toBeVisible();
  const deposit = page.getByRole("article", { name: "Security deposit", exact: true });
  await expect(deposit.getByText("The tenant pays a refundable deposit of INR 24,000.", { exact: false })).toBeVisible();
  if (process.env.PACE_DEMO) await deposit.scrollIntoViewIfNeeded();
  await pauseRecording(2800);
  await page.getByRole("button", { name: "हिन्दी (Hindi)", exact: true }).click();
  await expect(deposit.getByText("किरायेदार INR 24,000", { exact: false })).toBeVisible();
  if (artifactDir) {
    await deposit.scrollIntoViewIfNeeded();
    await capture(page, "bilingual-clauses.png");
  }
  await pauseRecording();
  await page.getByRole("button", { name: "Attention flags" }).click();
  await expect(page.getByRole("heading", { name: "No clear deposit refund deadline" })).toBeVisible();
  await capture(page, "attention-flags.png");
  await pauseRecording();
  const noticeFlag = page.getByRole("article").filter({ hasText: "Notice period is not clear" });
  await noticeFlag.getByRole("button", { name: "Legal background" }).click();
  const source = page.getByRole("dialog", { name: "Legal background" });
  await expect(source.getByRole("link", { name: "Archived PDF · p. 38", exact: true })).toHaveAttribute("href", /web\.archive\.org.*#page=38$/);
  await capture(page, "legal-background.png");
  await pauseRecording();
  await source.getByRole("button", { name: "Close" }).click();
  const flag = page.getByRole("article").filter({ hasText: "No clear deposit refund deadline" });
  await flag.getByRole("button", { name: "View source clause" }).click();
  await expect(deposit).toBeFocused();
  await deposit.getByRole("button", { name: "Page 1" }).click();
  await page.getByRole("button", { name: "Show PDF preview" }).click();
  const original = page.getByRole("img", { name: "Original agreement page 1" });
  await expect(original).toBeVisible();
  await expect.poll(() => original.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
  await pauseRecording(3500);
  await page.getByRole("button", { name: "English", exact: true }).click();
  await page.getByRole("button", { name: "Ask a question" }).click();
  await page.getByRole("button", { name: "When is my deposit returned?" }).click();
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByRole("log").getByText("The clause does not give a refund deadline", { exact: false })).toBeVisible();
  await capture(page, "grounded-chat.png");
  await pauseRecording(5500);
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export PDF" }).click();
  expect((await download).suggestedFilename()).toBe("legal-lite-sample-review.pdf");
  expect(requests).toEqual([]);
  await pauseRecording(1200);
});

test("private workspace uploads, analyzes, reopens saved chat, downloads, and deletes", async ({ page }) => {
  const email = `rental-${Date.now()}@example.com`;
  await page.goto("/workspace");
  await page.getByLabel("Rental agreement file").setInputFiles(sample);
  const form = page.getByRole("dialog", { name: "Create an account" });
  await form.getByRole("textbox", { name: "Email" }).fill(email);
  await form.getByLabel("Password").fill("synthetic-playwright-only");
  await form.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "rental-agreement.pdf", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Analyze agreement" }).click();
  const deposit = page.getByRole("article", { name: "Security deposit", exact: true });
  await expect(deposit).toBeVisible();
  await page.getByRole("button", { name: "Ask a question" }).click();
  await page.getByRole("textbox", { name: "Question about this agreement" }).fill("When is my deposit returned?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("The clause does not give a refund deadline.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Page 1", exact: true }).click();
  await expect(deposit).toBeFocused();
  await page.reload();
  await page.getByRole("button", { name: "Ask a question" }).click();
  await expect(page.getByRole("log").getByText("When is my deposit returned?", { exact: true })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export PDF" }).click();
  expect((await download).suggestedFilename()).toBe("legal-lite-review.pdf");
  await page.getByRole("button", { name: "Delete document" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(page.getByText("No agreements yet")).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const login = page.getByRole("dialog", { name: "Sign in to Legal Lite" });
  await login.getByRole("textbox", { name: "Email" }).fill(email);
  await login.getByLabel("Password").fill("synthetic-playwright-only");
  await login.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  await page.getByRole("link", { name: "Legal Lite", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
});

test("live review uses an existing session and private views recover when it expires", async ({ page }) => {
  const registration = await page.request.post("/api/v1/auth/register", {
    data: { email: `live-${Date.now()}@example.com`, password: "synthetic-playwright-only" },
  });
  expect(registration.status()).toBe(201);
  await page.goto("/workspace?document=sample");
  await page.getByRole("button", { name: "Run live review" }).click();
  await expect(page.getByRole("heading", { name: "Sample Rental Agreement.pdf", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
  const documentUrl = page.url();
  expect((await page.request.delete(`/api/v1/documents/${new URL(documentUrl).searchParams.get("document")}`)).status()).toBe(204);
  await page.context().clearCookies({ name: "legal_lite_session" });
  await page.getByRole("button", { name: "My documents", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Sign in to continue" })).toBeVisible();
});

test("mobile view does not overflow and handles invalid files", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Read between the legal lines." })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await capture(page, "mobile-landing.png");
  await page.getByRole("banner").getByRole("link", { name: "Open workspace" }).click();
  await expect(page.getByRole("button", { name: "Choose file" })).toBeVisible();
  await capture(page, "mobile.png", true);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.getByLabel("Rental agreement file").setInputFiles({ name: "not-an-agreement.txt", mimeType: "text/plain", buffer: Buffer.from("synthetic") });
  await expect(page.getByRole("region", { name: "Upload your agreement" }).getByRole("alert")).toContainText("Choose a PDF");
  await page.getByRole("button", { name: "Try a sample" }).click();
  await expect(page.getByRole("article", { name: "Security deposit", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});

test("workspace theme changes the review and stays selected across pages and reloads", async ({ page }) => {
  await page.route("**/api/v1/**", (route) => route.abort());
  await page.goto("/?document=sample"); // Preserve old shared sample links.
  await expect(page).toHaveURL(/\/workspace\?document=sample$/);
  const mode = page.getByRole("button", { name: "Dark mode" });
  const clause = page.getByRole("article", { name: "Security deposit", exact: true });
  await expect(mode).toHaveAttribute("aria-pressed", "false");
  await expect(clause).toBeVisible();
  const light = await clause.evaluate((element) => getComputedStyle(element).backgroundColor);
  await mode.click();
  await expect(mode).toHaveAttribute("aria-pressed", "true");
  await expect(clause).not.toHaveCSS("background-color", light);
  await page.getByRole("button", { name: "हिन्दी (Hindi)", exact: true }).click();
  await expect(clause.getByText("किरायेदार INR 24,000", { exact: false })).toBeVisible();
  await capture(page, "dark-review.png");
  await page.getByRole("button", { name: "Back to upload" }).click();
  await expect(mode).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await expect(mode).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  const dialog = page.getByRole("dialog", { name: "Sign in to Legal Lite" });
  await expect(dialog).toHaveCSS("color-scheme", "dark");
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
  await page.getByRole("link", { name: "Legal Lite", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByRole("heading", { name: "Review an agreement." })).toBeVisible();
  await expect(mode).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Try a sample" }).click();
  await expect(mode).toHaveAttribute("aria-pressed", "true");
  await mode.click();
  await page.reload();
  await expect(mode).toHaveAttribute("aria-pressed", "false");
  await expect(clause).toHaveCSS("background-color", light);
});
