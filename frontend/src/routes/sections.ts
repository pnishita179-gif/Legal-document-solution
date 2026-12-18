/**
 * The app's navigation in one place. The sidebar has eleven entries; five of them ("sections") group related pages
 * behind a row of tabs. Old URLs (for example /risks or /admin/audit-logs) redirect to their new home.
 */
export interface SectionTab { path: string; label: string; perm?: string | string[] }
export interface Section { path: string; label: string; tabs: SectionTab[] }

export const SECTIONS = {
  tasks: {
    path: "/tasks", label: "My tasks", tabs: [
      { path: "/tasks/reviews", label: "My reviews" },
      { path: "/tasks/approvals", label: "Waiting for approval" },
      { path: "/tasks/notifications", label: "Notifications" },
    ],
  },
  review: {
    path: "/review", label: "Review tools", tabs: [
      { path: "/review/risks", label: "Risks" },
      { path: "/review/compare", label: "Compare versions" },
      { path: "/review/compare-contracts", label: "Compare contracts" },
      { path: "/review/clause-across", label: "One clause, all contracts" },
      { path: "/review/comments", label: "Comment check" },
      { path: "/review/processing", label: "Processing status" },
    ],
  },
  tracker: {
    path: "/tracker", label: "Tracker", tabs: [
      { path: "/tracker/objections", label: "Objections" },
      { path: "/tracker/comments", label: "Open comments" },
      { path: "/tracker/obligations", label: "Obligations" },
      { path: "/tracker/renewals", label: "Renewals" },
    ],
  },
  library: {
    path: "/library", label: "Library", tabs: [
      { path: "/library/templates", label: "Standard templates" },
      { path: "/library/clauses", label: "Clause bank" },
      { path: "/library/brands", label: "Brands" },
      { path: "/library/knowledge", label: "Policies & guidance" },
      { path: "/library/checklists", label: "Required clauses" },
    ],
  },
  settings: {
    path: "/settings", label: "Settings", tabs: [
      { path: "/settings/users", label: "Users & roles", perm: ["users.manage", "roles.manage"] },
      { path: "/settings/risk-rules", label: "Risk rules", perm: "risk_rules.manage" },
      { path: "/settings/workflow", label: "Approval workflow", perm: "workflow.assign" },
      { path: "/settings/audit", label: "Audit log", perm: "audit.read" },
      { path: "/settings/system", label: "System", perm: "settings.manage" },
    ],
  },
} satisfies Record<string, Section>;

/** Old URL → new URL. Query strings are kept, so deep links such as /comparison?agreement=… still work. */
export const MOVED: Record<string, string> = {
  "/my-reviews": "/tasks/reviews",
  "/notifications": "/tasks/notifications",
  "/workflows": "/tasks/approvals",
  "/ai-review": "/review/processing",
  "/risks": "/review/risks",
  "/comparison": "/review/compare",
  "/comment-resolution": "/review/comments",
  "/templates": "/library/templates",
  "/clause-library": "/library/clauses",
  "/knowledge": "/library/knowledge",
  "/checklists": "/library/checklists",
  "/admin/users": "/settings/users",
  "/admin/risk-configuration": "/settings/risk-rules",
  "/admin/audit-logs": "/settings/audit",
  "/admin/settings": "/settings/system",
};

export const allowed = (tab: SectionTab, can: (p: string) => boolean) => !tab.perm || [tab.perm].flat().some(can);
