/**
 * Plain-language help: what each role does, how a contract moves through Lexora, and step-by-step "How do I…?"
 * answers. Shown in the Help panel (the ? button in the top bar), the welcome card and the home page.
 */

export interface HelpTask {
  id: string;
  title: string;
  /** Who usually does this, in everyday words. */
  who: string;
  steps: string[];
  /** Where "Take me there" goes. */
  to?: string;
  /** Hidden unless the user has one of these permissions. */
  perm?: string | string[];
  /** Extra words people may type to find this. */
  words?: string;
  topic: "Start" | "Review" | "Approve" | "After signing" | "Find" | "Admin";
}

export const TOPICS: HelpTask["topic"][] = ["Start", "Review", "Approve", "After signing", "Find", "Admin"];
export const TOPIC_LABEL: Record<HelpTask["topic"], string> = {
  Start: "Getting a contract in", Review: "Reviewing a contract", Approve: "Approving", "After signing": "After it is signed",
  Find: "Finding things", Admin: "Setup (admins)",
};

/** How a contract moves, start to finish. */
export const JOURNEY = [
  { title: "Request", text: "A business team asks Legal for a contract (optional)." },
  { title: "Upload", text: "The contract file is added to Lexora." },
  { title: "AI reads it", text: "Lexora finds the key terms, dates and risks in about a minute." },
  { title: "Legal review", text: "A lawyer checks the risks and comments, and asks for changes if needed." },
  { title: "Sign-offs", text: "Finance and the business owner say yes." },
  { title: "Final approval", text: "The Legal Head gives the final yes." },
  { title: "Signed copy", text: "The signed copy is uploaded and checked against what was approved." },
  { title: "Follow-up", text: "Lexora reminds people about payments, reports and renewal dates." },
];

/** One line per role: what this person mostly does in Lexora. */
export const ROLE_GUIDE: Record<string, { does: string; start: { label: string; to: string } }> = {
  "Super Admin": { does: "You set up users, roles, approval rules and system settings. You can also see and do everything else.", start: { label: "Open settings", to: "/settings" } },
  "Legal Admin": { does: "You lead Legal: assign contracts to reviewers, and give the final approval once Finance and the business have signed off.", start: { label: "See what is waiting for you", to: "/tasks/approvals" } },
  "Legal Reviewer": { does: "You review contracts: check the risks the AI found, reply to comments, and send the contract for approval.", start: { label: "Open my reviews", to: "/tasks/reviews" } },
  "Finance Reviewer": { does: "You check the money terms and sign off (or raise a concern) when a contract is sent for approval.", start: { label: "See what is waiting for you", to: "/tasks/approvals" } },
  "Procurement Reviewer": { does: "You check supplier contracts and upload new or revised versions.", start: { label: "Open my reviews", to: "/tasks/reviews" } },
  "Compliance Reviewer": { does: "You check contracts against company policy and raise concerns where needed.", start: { label: "Open my reviews", to: "/tasks/reviews" } },
  "Department User": { does: "You ask Legal for new contracts and sign off as the business owner for your department.", start: { label: "Request a contract", to: "/requests" } },
  Management: { does: "You can see every contract, its risks and reports. You don't need to approve or upload anything.", start: { label: "Open reports", to: "/reports" } },
};

export const TASKS: HelpTask[] = [
  // ── Getting a contract in
  {
    id: "request", topic: "Start", title: "Ask Legal for a new contract", who: "Business teams", to: "/requests",
    words: "request intake new contract need ask legal",
    steps: ["Open Contract requests in the left menu.", "Click New request and fill in what you need (purpose, other company, value, date needed).", "Click Submit. Legal accepts it, then uploads the contract against your request."],
  },
  {
    id: "upload", topic: "Start", title: "Upload a new contract", who: "Legal, Procurement", to: "/upload", perm: "agreements.create",
    words: "upload add new file docx pdf import",
    steps: ["Click the blue Upload button (top right).", "Drag the Word or PDF file into the box.", "Leave “New agreement” and “Detect automatically” selected, then click Upload.", "Wait about a minute: the AI reads the contract and finds risks and dates."],
  },
  {
    id: "upload-request", topic: "Start", title: "Upload the contract for a request", who: "Legal", to: "/requests", perm: "agreements.create",
    words: "request link connect upload contract accepted",
    steps: ["Open Contract requests and click the accepted request.", "Click Upload the contract. The form is filled in from the request.", "Add the file and click Upload. The request moves to the Done tab as “Contract in review”."],
  },
  {
    id: "revised", topic: "Start", title: "Upload a revised version", who: "Legal, Procurement", perm: "agreements.create",
    words: "revised version new version v2 updated draft redline",
    steps: ["Open the contract.", "Click More (top right) → Upload revised version.", "Add the file and click Upload. Lexora shows what changed and whether earlier comments were fixed."],
  },
  {
    id: "create", topic: "Start", title: "Draft a contract from a template", who: "Legal", to: "/create", perm: "agreements.create",
    words: "create draft generate template write new",
    steps: ["Open Create document in the left menu.", "Pick a standard template and fill in the details.", "Click Create. The draft opens like any uploaded contract."],
  },

  // ── Reviewing
  {
    id: "assign", topic: "Review", title: "Give a contract to a reviewer", who: "Legal Head", perm: "workflow.assign",
    words: "assign reviewer allocate give hand over",
    steps: ["Open the contract.", "Click Assign (top right).", "Choose the reviewer and a due date, then click Assign. They get a notification."],
  },
  {
    id: "review", topic: "Review", title: "Review a contract", who: "Legal Reviewer", to: "/tasks/reviews",
    words: "review start check read risks my reviews",
    steps: ["Open My tasks → My reviews and click the contract.", "Click Start review.", "Read the Risks tab: for each risk choose Dismiss, Modify or Escalate.", "Read the Comments tab and reply where needed.", "When you are happy, click Request approval."],
  },
  {
    id: "risks", topic: "Review", title: "Understand the risks the AI found", who: "Everyone",
    words: "risk risks high medium low red flag score",
    steps: ["Open the contract and click the Risks tab.", "Each risk shows the clause, why it matters and a suggested fix.", "Click a risk to jump to that clause in the document.", "Red (High) risks stop the approval until they are dismissed, lowered or fixed in a new version."],
  },
  {
    id: "comment", topic: "Review", title: "Add a comment on a clause", who: "Reviewers",
    words: "comment note remark clause paragraph",
    steps: ["Open the contract on the Document tab.", "Point at a paragraph: a small speech-bubble icon appears on its right. Click it.", "Type your comment and click Add comment."],
  },
  {
    id: "objection", topic: "Review", title: "Raise a concern (objection)", who: "Finance, Compliance, any reviewer",
    words: "objection concern disagree raise flag issue problem stop",
    steps: ["Open the contract on the Document tab.", "Point at the paragraph and click the speech-bubble icon.", "Tick “This is an objection”, explain the concern, and click Raise objection.", "Legal must accept or overrule it before the contract can be approved."],
  },
  {
    id: "compare", topic: "Review", title: "See what changed between versions", who: "Everyone", to: "/review/compare",
    words: "compare versions changes difference diff redline v1 v2",
    steps: ["Open the contract.", "Click More → Compare versions.", "Pick the two versions. Added text is green, removed text is red."],
  },

  // ── Approving
  {
    id: "send-approval", topic: "Approve", title: "Send a contract for approval", who: "Legal Reviewer",
    words: "request approval send submit approve",
    steps: ["Open the contract and click Request approval (top right).", "If Lexora lists open items, fix them or click Proceed with warnings.", "Finance and the business owner are asked to sign off, then the Legal Head."],
  },
  {
    id: "signoff", topic: "Approve", title: "Sign off (Finance or business owner)", who: "Finance, Department user", to: "/tasks/approvals",
    words: "sign off signoff approve finance business owner yes",
    steps: ["Open My tasks → Waiting for approval.", "Click the contract's title to read its summary and risks first.", "Click Sign off on your step. Or click Ask for changes and say why.", "The same buttons are on the contract under History → Approvals & sign-offs."],
  },
  {
    id: "final", topic: "Approve", title: "Give the final approval", who: "Legal Head", to: "/tasks/approvals",
    words: "final approval approve legal head",
    steps: ["Open My tasks → Waiting for approval. Contracts ready for you say “Ready for your final approval”.", "Open the contract and click Final approval.", "If items are still open, Lexora lists them. Fix them, or override with a reason."],
  },
  {
    id: "blocked", topic: "Approve", title: "Why can't this contract be approved?", who: "Legal",
    words: "blocked blocker stuck cannot approve warnings open items why",
    steps: ["Open the contract. The yellow box on the right says how many items block approval.", "High risks: in the Risks tab, Dismiss them or Modify them to a lower level (Accept alone does not clear them).", "Objections: in Comments → Objections, Legal accepts or overrules them.", "Required comments: reply to them, or fix them in a revised version."],
  },
  {
    id: "skipped", topic: "Approve", title: "Why was the business owner skipped?", who: "Everyone",
    words: "skipped business owner department missing sign off",
    steps: ["The business owner sign-off goes to a Department user in the contract's department.", "If that department has no Department user, Lexora skips the step and says why.", "To change it, set the right department on the contract's Details tab before requesting approval."],
  },

  // ── After signing
  {
    id: "signed", topic: "After signing", title: "Upload the signed copy", who: "Legal", perm: "agreements.create",
    words: "signed copy executed final scan signature",
    steps: ["Open the approved contract.", "Click More → Upload signed copy and add the file.", "Lexora compares it with the approved version. See the result in Changes → Signed copy check."],
  },
  {
    id: "obligations", topic: "After signing", title: "Track payments, reports and deliveries", who: "Contract owners", to: "/tracker/obligations",
    words: "obligation obligations deliverable payment report due task follow up",
    steps: ["Open Tracker → Obligations to see everything due across contracts.", "Or open one contract and click the Obligations tab.", "Mark items done as they happen. Lexora reminds owners before the due date."],
  },
  {
    id: "renewals", topic: "After signing", title: "See which contracts are ending soon", who: "Everyone", to: "/tracker/renewals",
    words: "renewal renew expiry expiring ending notice extend calendar",
    steps: ["Open Tracker → Renewals for contracts that need a decision.", "Or open Calendar to see expiry and notice dates by month.", "Open a contract and click More → Start renewal to begin."],
  },

  // ── Finding
  {
    id: "find", topic: "Find", title: "Find a contract", who: "Everyone", to: "/agreements",
    words: "find search look contract agreement where",
    steps: ["Type a name, the other company, a brand or a contract ID into the search box at the top.", "Or open Agreements and use the filters (department, risk, status).", "Note: the small box inside a filter only searches that filter's options."],
  },
  {
    id: "mine", topic: "Find", title: "See what is waiting for me", who: "Everyone", to: "/tasks",
    words: "my tasks todo waiting pending inbox",
    steps: ["Open My tasks in the left menu.", "My reviews: contracts given to you to review.", "Waiting for approval: contracts that need your sign-off.", "Notifications: everything that happened to your contracts."],
  },
  {
    id: "who", topic: "Find", title: "See who uploaded or changed a contract", who: "Everyone",
    words: "who uploaded owner history activity audit changed",
    steps: ["Open the contract and click the History tab → Activity log.", "Each line says who did what and when (for example “Arjun Mehta uploaded a document”).", "The Repository page also shows who added each version."],
  },
  {
    id: "ask", topic: "Find", title: "Ask a question about a contract", who: "Everyone", to: "/assistant", perm: "assistant.use",
    words: "ask ai assistant chat question answer",
    steps: ["Open AI Assistant in the left menu.", "Pick a contract (or all contracts) and type your question in plain words.", "The answer shows which clause it came from, so you can check it."],
  },
  {
    id: "reports", topic: "Find", title: "Download a report", who: "Management, Legal", to: "/reports", perm: "reports.read",
    words: "report reports export excel pdf download summary",
    steps: ["Open Reports in the left menu.", "Pick the report and the filters.", "Click Export for PDF or Excel. For one contract, open it and click More → Consolidated report."],
  },

  // ── Admin
  {
    id: "users", topic: "Admin", title: "Add a user or change their role", who: "Super Admin", to: "/settings/users", perm: ["users.manage", "roles.manage"],
    words: "user users add role permission access people",
    steps: ["Open Settings → Users & roles.", "Click Add user, or click a user to change their role and department.", "Save. The change applies the next time they sign in."],
  },
  {
    id: "email", topic: "Admin", title: "Turn email alerts on or off", who: "Super Admin", to: "/settings/system", perm: "settings.manage",
    words: "email mail alerts notifications smtp",
    steps: ["Open Settings → System.", "Find notifications.email_enabled and switch it on or off.", "Save. People still see alerts in the bell icon either way."],
  },
  {
    id: "rules", topic: "Admin", title: "Change the approval steps or risk rules", who: "Super Admin, Legal Head", to: "/settings/workflow", perm: ["workflow.assign", "risk_rules.manage"],
    words: "workflow approval chain rules risk scoring configure",
    steps: ["Open Settings → Approval workflow to change who signs off.", "Open Settings → Risk rules to change what counts as a high risk.", "Changes apply to contracts sent for approval from now on."],
  },
];

/** One-line explanations shown under each page's tabs and on hover in the menu. */
export const PAGE_HINTS: Record<string, string> = {
  "/": "Your starting point: what needs you today, and how your contracts are doing.",
  "/requests": "Business teams ask Legal for a new contract here. Legal accepts the request and uploads the contract.",
  "/agreements": "Every contract you can see, with filters. Click one to open it.",
  "/repository": "Contracts filed in folders, with every version and who added it.",
  "/upload": "Add a contract file. The AI reads it and finds risks and key dates.",
  "/create": "Draft a new contract from a standard template.",
  "/tasks": "Everything waiting for you: reviews, sign-offs and notifications.",
  "/assistant": "Ask questions about your contracts in plain words.",
  "/review": "Tools for looking closely at contracts: risks, comparisons and comment checks.",
  "/tracker": "Follow-up after review: concerns, open comments, obligations and renewals.",
  "/calendar": "Expiry, notice and renewal dates by month.",
  "/reports": "Download summaries of your contracts as PDF or Excel.",
  "/library": "Your company's standard wording: templates, clauses, brands and policies.",
  "/settings": "Users, roles, approval rules and system settings.",
  "/tasks/reviews": "Contracts given to you to review. Click one to open it.",
  "/tasks/approvals": "Contracts waiting for a sign-off or final approval from you.",
  "/tasks/notifications": "Everything that happened to your contracts, newest first.",
  "/review/risks": "All risks the AI found, across all contracts. Red ones need attention first.",
  "/review/compare": "Pick a contract and two versions to see what changed.",
  "/review/compare-contracts": "Put two different contracts side by side.",
  "/review/clause-across": "See how one clause (for example, payment terms) reads in every contract.",
  "/review/comments": "Checks whether each reviewer comment was fixed in the newer version.",
  "/review/processing": "Shows the AI's progress reading each uploaded file.",
  "/tracker/objections": "Concerns raised by reviewers. Open ones stop approval until Legal decides.",
  "/tracker/comments": "Comments nobody has answered yet.",
  "/tracker/obligations": "Payments, reports and deliveries the contracts require, with due dates.",
  "/tracker/renewals": "Contracts ending soon that need a renew / don't renew decision.",
  "/library/templates": "Standard contract templates to draft from and compare against.",
  "/library/clauses": "Approved wording for each clause, with fallbacks.",
  "/library/brands": "Product brands, used to tag contracts automatically.",
  "/library/knowledge": "Policies and guidance the AI uses when it reviews.",
  "/library/checklists": "Clauses each type of contract must contain.",
  "/settings/users": "Add people and choose what they can do.",
  "/settings/risk-rules": "Decide what the AI treats as high, medium or low risk.",
  "/settings/workflow": "Choose who signs off before the final approval.",
  "/settings/audit": "A record of every action: who did what, and when.",
  "/settings/system": "System switches, such as email alerts.",
};

export const can = (perm: HelpTask["perm"], check: (p: string) => boolean) => !perm || [perm].flat().some(check);
