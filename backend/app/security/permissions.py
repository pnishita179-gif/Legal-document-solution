"""Role → permission matrix (seeded into the roles/permissions tables, enforced server-side)."""

PERMISSIONS: dict[str, str] = {
    "agreements.read_all": "View agreements across all departments",
    "agreements.create": "Create agreements and upload documents",
    "agreements.update": "Edit agreement metadata",
    "agreements.archive": "Archive agreements",
    "agreements.delete": "Permanently delete agreements",
    "documents.download": "Download original documents",
    "reviews.comment": "Add review comments and annotations",
    "reviews.verify": "Accept, dismiss, modify or escalate AI findings; verify metadata",
    "resolutions.override": "Override AI comment resolution status",
    "workflow.assign": "Assign and reassign reviewers",
    "workflow.transition": "Move agreements through review stages",
    "approvals.decide": "Approve or reject agreements",
    "templates.manage": "Manage standard templates",
    "clauses.manage": "Create and edit library clauses",
    "clauses.approve": "Approve library clauses and templates",
    "checklists.manage": "Manage review checklists",
    "knowledge.manage": "Manage the legal knowledge base",
    "risk_rules.manage": "Configure risk rules and thresholds",
    "users.manage": "Manage users",
    "roles.manage": "Manage roles and permissions",
    "settings.manage": "Manage system settings",
    "audit.read": "View audit logs",
    "reports.read": "View and export reports",
    "assistant.use": "Use the AI legal assistant",
    "ai.run": "Run or re-run AI analysis",
}

ALL = set(PERMISSIONS)
REVIEW_BASE = {"agreements.create", "documents.download", "reviews.comment", "reports.read", "assistant.use",
               "workflow.transition"}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "Super Admin": ALL,
    "Legal Admin": ALL - {"users.manage", "roles.manage", "settings.manage"},
    "Legal Reviewer": REVIEW_BASE | {"agreements.read_all", "agreements.update", "reviews.verify", "resolutions.override",
                                     "ai.run"},
    "Finance Reviewer": REVIEW_BASE | {"reviews.verify"},
    "Procurement Reviewer": REVIEW_BASE | {"reviews.verify"},
    "Management Approver": {"agreements.read_all", "documents.download", "approvals.decide", "reports.read",
                            "assistant.use", "reviews.comment", "workflow.transition"},
    "Department User": {"agreements.create", "documents.download", "reports.read", "assistant.use", "reviews.comment"},
}

ROLE_DESCRIPTIONS = {
    "Super Admin": "Manages system configuration, users and permissions",
    "Legal Admin": "Manages legal policies, templates, review assignments and risk rules",
    "Legal Reviewer": "Reviews AI findings, adds comments, verifies comment resolution and requests modifications",
    "Finance Reviewer": "Reviews financial obligations and payment terms",
    "Procurement Reviewer": "Reviews vendor responsibilities and procurement conditions",
    "Management Approver": "Provides final approval where required by the workflow",
    "Department User": "Uploads documents and tracks review progress",
}
