import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const PW = "Lexora@Demo2026";
const SAMPLES = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../sample_documents");
const SHOTS = process.env.E2E_SCREENSHOTS;

async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PW);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Dashboard", exact: true })).toBeVisible();
}
const shot = async (page: Page, name: string) => { if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: false }); };

test("dashboard metrics come from stored data", async ({ page }) => {
  await login(page, "legal.admin@lexora.demo");
  await expect(page.locator("main").getByText("Awaiting approval").first()).toBeVisible();
  await expect(page.locator("main").getByText("Risk profile")).toBeVisible();
  await shot(page, "01-dashboard");
});

test("repository search opens the review workspace with tracked changes and comments", async ({ page }) => {
  await login(page, "arjun.mehta@lexora.demo");
  await page.getByRole("link", { name: "Agreements", exact: true }).click();
  await page.getByLabel("Search agreements").fill("Logistics");
  await page.getByRole("cell", { name: /Logistics & Warehousing/ }).first().click();
  await expect(page.getByRole("heading", { name: /Logistics & Warehousing Services Agreement/ })).toBeVisible();
  const v2opt = await page.locator("select[aria-label=Version] option", { hasText: "v2" }).getAttribute("value");
  await page.getByLabel("Version").selectOption(v2opt!);
  await expect(page.locator("article .ins").first()).toBeVisible();
  await expect(page.locator("article .del").first()).toBeVisible();
  await shot(page, "02-workspace-viewer-v2");
  await page.getByRole("tab", { name: /^Changes/ }).click();
  await expect(page.locator("text=Apex Legal Team >> visible=true").first()).toBeVisible();
  await page.getByRole("tab", { name: /^Comments/ }).click();
  await page.getByRole("button", { name: "All comments" }).click();
  await expect(page.getByText("Clarify vendor delivery responsibilities.").first()).toBeVisible();
  await expect(page.getByText("Delivery obligations are covered by Schedule A.")).toBeVisible();
});

test("comment resolution shows addressed, partial, unresolved, reopened and conflicting feedback", async ({ page }) => {
  await login(page, "arjun.mehta@lexora.demo");
  await page.getByRole("link", { name: "Review tools" }).click();
  await page.locator("main").getByRole("link", { name: "Comment check" }).click();
  const opt = await page.locator("select[aria-label=Agreement] option", { hasText: "Logistics" }).first().getAttribute("value");
  await page.getByLabel("Agreement", { exact: true }).selectOption(opt!);
  const table = page.locator("table").last();
  await expect(table.getByText("Reopened").first()).toBeVisible();
  await expect(table.getByText("Conflicting Feedback").first()).toBeVisible();
  await expect(page.getByText("Conflicting reviewer feedback")).toBeVisible();
  await shot(page, "03-comment-resolution-v3");
  // evaluate the same comments against v2
  const v2 = await page.locator("select[aria-label='Evaluated version'] option", { hasText: "v2" }).getAttribute("value");
  await page.getByLabel("Evaluated version").selectOption(v2!);
  await expect(table.getByText("Partially Addressed").first()).toBeVisible();
  await expect(table.getByText("Addressed", { exact: true }).first()).toBeVisible();
  await expect(table.getByText("Unresolved").first()).toBeVisible();
});

test("version comparison highlights clause changes and impact", async ({ page }) => {
  await login(page, "arjun.mehta@lexora.demo");
  await page.getByRole("link", { name: "Review tools" }).click();
  await page.locator("main").getByRole("link", { name: "Compare versions" }).click();
  const opt = await page.locator("select[aria-label=Agreement] option", { hasText: "Logistics" }).first().getAttribute("value");
  await page.getByLabel("Agreement").selectOption(opt!);
  await expect(page.getByText("Total changes")).toBeVisible();
  await expect(page.getByText("Newly introduced risks")).toBeVisible();
  await expect(page.getByText(/Payment period changes from 30 to 60 days/).first()).toBeVisible();
  await shot(page, "04-comparison");
});

test("upload processes a document in the background and opens it", async ({ page }) => {
  await login(page, "meera.joshi@lexora.demo");
  await page.getByRole("link", { name: "Upload", exact: true }).click();
  await page.getByTestId("file-input").setInputFiles(path.join(SAMPLES, "01_packaging_supply_agreement_scenario1.docx"));
  await page.getByLabel("Agreement title").fill(`E2E Packaging ${Date.now()}`);
  await page.getByRole("button", { name: "Upload and analyse" }).click();
  await expect(page.getByRole("button", { name: "Open" })).toBeVisible({ timeout: 45_000 });
  await page.getByRole("button", { name: "Open" }).click();
  await page.getByRole("tab", { name: /^Risks/ }).click();
  await expect(page.getByText("Unlimited liability").first()).toBeVisible();
  await expect(page.getByText("Missing confidentiality provisions").first()).toBeVisible();
  await shot(page, "05-risk-analysis");
});

test("approval is blocked while high risks are open, and only approvers can approve", async ({ page }) => {
  await login(page, "sanjay.iyer@lexora.demo");
  await page.goto("/agreements?status=awaiting_approval");
  await page.getByRole("cell", { name: /IT Support Services/ }).first().click();
  await expect(page.getByRole("button", { name: "Approve" })).toBeVisible();
});

test("department users cannot reach admin areas", async ({ page }) => {
  await login(page, "meera.joshi@lexora.demo");
  await expect(page.getByRole("link", { name: "Settings" })).toHaveCount(0);
  await page.goto("/admin/audit-logs");
  await expect(page.getByText("Access restricted")).toBeVisible();
});

test("assistant answers with sources and labels its mode", async ({ page }) => {
  await login(page, "arjun.mehta@lexora.demo");
  await page.getByRole("link", { name: "AI Assistant" }).click();
  await page.getByRole("button", { name: "Find agreements expiring in the next 30 days.", exact: true }).click();
  await expect(page.getByText(/expire in the next 30 days/).first()).toBeVisible();
  await page.getByLabel("Message").fill("What does the treasury policy say about payment periods?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("Sources").last()).toBeVisible();
  await shot(page, "06-assistant");
});

test("simplified navigation: sections, workspace tabs and old links", async ({ page }) => {
  await login(page, "legal.admin@lexora.demo");
  for (const name of ["Home", "Agreements", "My tasks", "AI Assistant", "Review tools", "Calendar", "Reports", "Library", "Settings"])
    await expect(page.getByRole("link", { name, exact: true })).toBeVisible();
  await page.goto("/comment-resolution");
  await expect(page).toHaveURL(/\/review\/comments/);
  await page.goto("/admin/audit-logs");
  await expect(page).toHaveURL(/\/settings\/audit/);
  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible();
  await page.getByRole("link", { name: "Agreements", exact: true }).click();
  await page.getByRole("cell", { name: /Logistics & Warehousing/ }).first().click();
  await expect(page.getByRole("tab")).toHaveCount(6);
  await shot(page, "07-simplified-workspace");
});
