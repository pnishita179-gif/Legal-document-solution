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
REVIEW_BASE = {"agreements.create", "documents.download", "reviews.comment", "reports.read", "assistant.use"}
# SOW: the Legal team runs the review and decides on AI findings. Finance, procurement and compliance share comments and
# objections (and finance signs off), so they get none of the LEGAL_ONLY permissions.
LEGAL_ONLY = {"workflow.transition", "reviews.verify"}
OTHER_REVIEWERS = ("Finance Reviewer", "Procurement Reviewer", "Compliance Reviewer")

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "Super Admin": ALL,
    "Legal Admin": ALL - {"users.manage", "roles.manage", "settings.manage"},
    "Legal Reviewer": REVIEW_BASE | {"agreements.read_all", "agreements.update", "reviews.verify", "resolutions.override",
                                     "ai.run", "workflow.transition"},
    "Finance Reviewer": REVIEW_BASE,
    "Procurement Reviewer": REVIEW_BASE,
    "Compliance Reviewer": REVIEW_BASE - {"agreements.create"},  # checks contracts; does not upload
    # SOW: management monitors pending agreements, risks and renewals; the Legal team gives the final approval.
    "Management Approver": {"agreements.read_all", "documents.download", "reports.read", "assistant.use", "reviews.comment"},
    "Department User": {"agreements.create", "documents.download", "reports.read", "assistant.use", "reviews.comment"},
}

ROLE_DESCRIPTIONS = {
    "Super Admin": "Admin: manages system configuration, users and permissions",
    "Legal Admin": "Legal Head: manages the playbook, templates, review assignments and risk rules, and gives final approval",
    "Legal Reviewer": "Legal team member: reviews AI findings, adds comments, verifies comment resolution and requests changes",
    "Finance Reviewer": "Finance team: reviews commercial and payment terms, shares comments and objections, and signs off within its authority",
    "Procurement Reviewer": "Procurement: reviews vendor responsibilities and tracks supplier agreements",
    "Compliance Reviewer": "Compliance team: reviews data protection, confidentiality and regulatory terms, shares comments and objections",
    "Management Approver": "Management: monitors pending agreements, risks and upcoming renewals (does not approve)",
    "Department User": "Business owner: raises contract requests, responds to review points and signs off before final approval",
}
