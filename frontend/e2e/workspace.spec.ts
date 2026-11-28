import { expect, test } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { setTimeout as displayFor } from "node:timers/promises";

const artifactDir = process.env.DEMO_ARTIFACT_DIR;
const sample = path.resolve("../sample_docs/rental-agreement.pdf");
const pauseRecording = (ms = 4200) => process.env.PACE_DEMO ? displayFor(ms) : Promise.resolve();

test("offline sample shows original text, Hindi, flagged clauses, and prepared answers", async ({ page }) => {
  await page.route("**/api/v1/**", (route) => route.abort());
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Read between the legal lines." })).toBeVisible();
  if (artifactDir) {
    await mkdir(artifactDir, { recursive: true });
    await page.screenshot({ path: path.join(artifactDir, "upload.png") });
  }
  await pauseRecording();
  await page.getByRole("button", { name: "Try a sample" }).click();
  await expect(page.getByText("OFFLINE SAMPLE", { exact: true })).toBeVisible();
  const deposit = page.getByRole("article", { name: "Security deposit", exact: true });
  await expect(deposit.getByText("The tenant pays a refundable deposit of INR 24,000.", { exact: false })).toBeVisible();
  if (process.env.PACE_DEMO) await deposit.scrollIntoViewIfNeeded();
  await pauseRecording(2800);
  await page.getByRole("button", { name: "Hindi", exact: true }).click();
  await expect(deposit.getByText("किरायेदार INR 24,000", { exact: false })).toBeVisible();
  if (artifactDir) {
    await deposit.scrollIntoViewIfNeeded();
    await page.screenshot({ path: path.join(artifactDir, "bilingual-clauses.png") });
  }
  await pauseRecording();
  await page.getByRole("button", { name: "Attention flags" }).click();
  await expect(page.getByRole("heading", { name: "No clear deposit refund deadline" })).toBeVisible();
  if (artifactDir) await page.screenshot({ path: path.join(artifactDir, "attention-flags.png") });
  await pauseRecording();
  const noticeFlag = page.getByRole("article").filter({ hasText: "Notice period is not clear" });
  await noticeFlag.getByRole("button", { name: "Legal background" }).click();
  const source = page.getByRole("dialog", { name: "Legal background" });
  await expect(source.getByRole("link", { name: "Archived PDF · p. 38", exact: true })).toHaveAttribute("href", /web\.archive\.org.*#page=38$/);
  if (artifactDir) await page.screenshot({ path: path.join(artifactDir, "legal-background.png") });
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
  if (artifactDir) await page.screenshot({ path: path.join(artifactDir, "grounded-chat.png") });
  await pauseRecording(5500);
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export PDF" }).click();
  expect((await download).suggestedFilename()).toBe("legal-lite-sample-review.pdf");
  await pauseRecording(1200);
});

test("private workspace uploads, analyzes, reopens saved chat, downloads, and deletes", async ({ page }) => {
  const email = `rental-${Date.now()}@example.com`;
  await page.goto("/");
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
});

test("mobile view does not overflow and handles invalid files", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Choose file" })).toBeVisible();
  if (artifactDir) await page.screenshot({ path: path.join(artifactDir, "mobile.png"), fullPage: true });
  await page.getByLabel("Rental agreement file").setInputFiles({ name: "not-an-agreement.txt", mimeType: "text/plain", buffer: Buffer.from("synthetic") });
  await expect(page.getByRole("region", { name: "Upload your agreement" }).getByRole("alert")).toContainText("Choose a PDF");
  await page.getByRole("button", { name: "Try a sample" }).click();
  await expect(page.getByRole("article", { name: "Security deposit", exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
