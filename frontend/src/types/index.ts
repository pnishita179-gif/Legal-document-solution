export type RiskLevel = "High" | "Medium" | "Low";

export interface User {
  id: string; full_name: string; email: string; roles: string[]; department: string | null; department_id: string | null;
  job_title: string; is_active: boolean; permissions?: string[]; last_login_at?: string | null; is_demo?: boolean;
  notification_prefs?: Record<string, { in_app?: boolean; email?: boolean }>;
}

export interface Paged<T> { items: T[]; total: number; page: number; page_size: number; pages: number }

export interface Version {
  id: string; version_number: number; label: string; change_note: string; processing_status: string; extraction_method: string | null;
  ocr_used: boolean; page_count: number | null; file_name: string; file_kind: "docx" | "pdf"; size_bytes: number; sha256: string;
  risk_score: number | null; created_at: string; detected_type: string | null; is_demo: boolean; is_signed_copy?: boolean;
}

export interface Job {
  id: string; version_id: string; status: string; stage: string; progress: number; error: string | null; attempts: number;
  stage_log: { stage: string; status?: string; at: string }[]; started_at: string | null; finished_at: string | null; created_at: string;
  agreement_id?: string; agreement_title?: string; version_number?: number; file_name?: string;
}

export interface Agreement {
  id: string; agreement_code: string; title: string; agreement_type: string; counterparty: string; department: string | null;
  department_id: string | null; description: string; tags: string[]; status: string; status_label: string; risk_level: RiskLevel | null;
  risk_score: number | null; assigned_reviewer: User | null; owner: User | null; current_version: number | null;
  current_version_id: string | null; processing_status: string | null; effective_date: string | null; expiry_date: string | null;
  renewal_date: string | null; renewal_type: string | null; notice_period_days: number | null; termination_notice_deadline: string | null;
  dates_verified: boolean; review_deadline: string | null; is_archived: boolean; is_demo: boolean; created_at: string; updated_at: string;
  open_comments?: number; days_left?: number;
  document_family: string | null; brands: string[]; molecule: string; therapy_area: string | null; plant: string | null; counterparty_role: string | null;
}

export interface Taxonomy {
  families: { name: string; types: string[] }[]; other: string; counterparty_roles: string[]; therapy_areas: string[]; plants: string[];
  relations: { key: string; label: string; inverse: string }[];
}
export interface Brand { id: string; name: string; molecule: string; therapy_area: string | null; source: string; is_active: boolean; is_demo: boolean; documents: number; updated_at: string }

export interface Fallback { text: string; approver: string; note: string }
export interface RedLine { position: string; signals: string[] }
export interface BankClause { id: string; title: string; category: string; clause_text: string; alternative_wording: string[]; fallbacks: Fallback[]; red_lines: RedLine[]; guidance: string; source: string; agreement_types: string[]; risk_category: string | null; approval_status: string; approved_at: string | null; effective_date: string | null; version: number; is_demo: boolean; updated_at: string }
export type BankStatus = "red_line" | "missing" | "different" | "fallback" | "preferred";
export interface BankCheckItem {
  status: BankStatus; similarity: number; extra_wording: boolean; found_inside: boolean;
  bank_clause: { id: string; title: string; category: string; category_label: string; preferred: string; fallbacks: Fallback[]; red_lines: RedLine[]; guidance: string; source: string; targeted: boolean };
  contract_clause: { id: string; clause_ref: string; title: string; text: string; paragraph_ids: string[] } | null;
  fallback: Fallback | null; red_line: { position: string; signal: string } | null;
}
export interface BankCheck { state: "done" | "processing" | "no_bank_clauses" | "no_version"; version_id?: string; version_number?: number; agreement_type?: string; items: BankCheckItem[]; summary: Record<BankStatus, number>; approvals_needed?: string[] }

export interface Blocker { type: "high_risk" | "unresolved_comment" | "open_objection"; id: string; title: string; status: string; author?: string }

export interface AgreementDetail extends Agreement {
  versions: Version[];
  counts: { risks: number; high_risks: number; comments: number; tracked_changes: number; unresolved_comments: number; open_objections: number; open_obligations: number };
  cycle: Cycle | null; renewal: RenewalView | null;
  latest_job: Job | null; blockers: Blocker[];
  assignments: { id: string; reviewer: User; role: string; status: string; due_date: string | null; escalated: boolean; notes: string; created_at: string }[];
  capabilities: Record<"edit" | "archive" | "delete" | "verify" | "override" | "assign" | "transition" | "decide" | "comment" | "upload" | "reanalyze" | "obligations", boolean>;
  request: { id: string; request_code: string; purpose: string; contract_value: number | null; currency: string; jurisdiction: string; required_by: string | null; requester: string | null } | null;
}

export type SignOffStatus = "pending" | "approved" | "changes_requested" | "skipped" | "cancelled";
export interface ApprovalTask {
  id: string; step_name: string; approver_role: string; is_final: boolean; approver: { id: string; full_name: string } | null;
  status: SignOffStatus; decided_by: string | null; decided_at: string | null; comment: string; can_sign: boolean; can_skip: boolean;
}
export interface ApprovalChain { tasks: ApprovalTask[]; waiting_for: string[]; ready_for_final: boolean; can_give_final: boolean }

export type RequestStatus = "draft" | "submitted" | "more_info_needed" | "accepted" | "declined" | "contract_uploaded";
export interface RequestCheck { ready: boolean; missing: { field: string; label: string; message: string }[]; warnings: { field: string; message: string; agreement_id?: string }[] }
export interface ContractRequest {
  id: string; request_code: string; title: string; contract_type: string; counterparty: string; our_entity: string;
  contract_value: number | null; currency: string; value_not_applicable: boolean; purpose: string; jurisdiction: string;
  required_by: string | null; notes: string; status: RequestStatus; status_label: string; requester: User | null;
  department: string | null; department_id: string | null; submitted_at: string | null; created_at: string; legal_note: string;
  handled_by: string | null; handled_at: string | null; agreement: { id: string; agreement_code: string; status: string } | null;
  check: RequestCheck; can_edit: boolean; can_decide: boolean; can_upload: boolean;
}

export interface Segment { t: string; k: "normal" | "ins" | "del" | "ins_del" | "move_to" | "move_from"; rev: string[]; c: string[] }
export interface Block {
  id: string; text: string; original_text?: string; style?: string | null; in_table?: boolean; page?: number;
  table?: { table: string; row: number; col: number } | null; segments?: Segment[]; ocr?: boolean;
}
export interface DocContent {
  version: Version; agreement_id: string; content: { format: "docx" | "pdf"; blocks: Block[]; warnings?: string[]; page_count?: number; ocr_pages?: number[]; ocr_unavailable_pages?: number[] } | null;
  paragraph_clause: Record<string, string>;
  sections: { heading: string; level: number; anchor_id: string; page: number | null }[];
  clauses: { id: string; clause_ref: string; title: string; category: string; paragraph_ids: string[]; page: number | null }[];
  risk_anchors: { id: string; severity: RiskLevel; title: string; paragraph_ids: string[] }[];
  comment_anchors: { id: string; author: string; paragraph_ids: string[]; word_comment_id: string | null; referenced_text: string | null }[];
  download_available: boolean;
}

export interface Risk {
  id: string; version_id: string; title: string; category: string; severity: RiskLevel; clause_text: string | null; reason: string;
  business_impact: string; policy_reference: string; recommended_action: string; suggested_clause: string | null;
  source_ref: { clause_ref?: string; clause_title?: string; paragraph_ids?: string[]; page?: number | null }; origin: string; weight: number;
  review_status: string; reviewer_note: string | null; is_new_in_version: boolean; change_note: string | null; rule_code: string | null;
  agreement_id?: string; agreement_title?: string; agreement_code?: string;
}

export interface Comment {
  id: string; version_id: string; version_number: number | null; source: "word" | "app"; word_comment_id: string | null; parent_id: string | null;
  author: string; initials: string | null; department: string | null; commented_at: string | null; text: string; referenced_text: string | null;
  paragraph_ids: string[]; paragraph_text: string | null; clause_ref: string | null; in_table: boolean; word_status: "resolved" | "open" | "unknown";
  anchor_status: string; unknown_fields: string[]; is_mandatory: boolean; is_new_observation: boolean; carried_from_id: string | null;
  replies?: Comment[]; app_replies?: { id: string; author: string; text: string; created_at: string }[]; thread_id?: string | null;
  objection?: { id: string; status: ObjectionItem["status"] } | null; can_mark_objection?: boolean;
}

export interface Resolution {
  id: string; comment_id: string; reviewer: string; department: string | null; original_comment: string; comment_date: string | null;
  origin_version: number; evaluated_version: number; evaluated_version_id: string; original_clause_ref: string | null; original_clause: string | null;
  requested_modification: string; intent: Record<string, unknown>; revised_clause_ref: string | null; revised_clause: string | null;
  ai_status: string; ai_explanation: string; evidence: { version: string; clause_ref: string | null; quote: string }[]; confidence: number;
  mode: string; word_status: string; human_status: string | null; human_reason: string | null; verified_at: string | null;
  effective_status: string; conflict_id: string | null; is_new_observation: boolean; paragraph_ids: string[];
}

export interface Conflict {
  id: string; topic: string; description: string; status: "open" | "resolved"; owner_id: string | null; agreed_requirement: string | null;
  positions: { comment_id: string; author: string; department: string | null; requested: string; text: string }[];
  discussion: { author: string; text: string; at: string }[];
}

export interface DiffOp { op: "equal" | "insert" | "delete"; text: string }
export interface ComparisonItem {
  id: string; order: number; change_type: "added" | "deleted" | "modified" | "moved" | "renumbered" | "unchanged"; category: string | null;
  base_clause_ref: string | null; target_clause_ref: string | null; base_title: string | null; target_title: string | null;
  base_text: string | null; target_text: string | null; similarity: number | null; diff_ops: DiffOp[];
  semantic_change: { kinds?: string[]; explanation?: string; ai_explanation?: string; impact?: string; mode?: string } | null; is_material: boolean;
}
export interface Comparison {
  id: string; base_version: number; target_version: number; base_version_id: string; target_version_id: string; mode: string;
  stats: Record<string, number>; items: ComparisonItem[];
  risk_changes: { new_risks: { title: string; severity: string; category: string }[]; resolved_risks: { title: string; severity: string }[];
    changed_risks: { title: string; from: string; to: string }[]; base_score: number | null; target_score: number | null };
}

export interface Notification { id: string; type: string; title: string; message: string; link: string | null; is_read: boolean; created_at: string }
export interface SystemStatus {
  ai_mode: "watsonx" | "demo" | "disabled"; watsonx_configured: boolean; watsonx_model: string; embedding_model: string; search_backend: string;
  storage_backend: string; background_jobs: string; smtp_configured: boolean; ocr_available: boolean; max_upload_mb: number; environment: string;
}

// ---------------------------------------------------------------- drafting (Phase 3)
export interface DraftField {
  key: string; label: string; kind: "text" | "textarea" | "date" | "number" | "money" | "bool" | "select" | "brands";
  required: boolean; help: string; options: string[] | null; default: unknown; placeholder: string;
}
export interface DraftTemplate {
  key: string; title: string; agreement_type: string; description: string; party_term: string; fields: DraftField[];
  sections: { key: string; heading: string; bank: string | null; conditional: boolean }[];
}
export interface DraftOption { key: string; label: string; text: string; approver: string | null; note: string }
export interface DraftSection {
  key: string; number: number | null; heading: string; reason: string; source: "bank" | "standard"; required: boolean; expected: boolean;
  bank_clause: { id: string; title: string; category: string; guidance: string; source: string; red_lines: RedLine[]; targeted: boolean } | null;
  options: DraftOption[]; choice: string; custom_text: string; intro: string[]; text: string; approver: string | null; problem: string | null;
}
export interface DraftPreview {
  template: DraftTemplate; answers: Record<string, unknown>; errors: Record<string, string>; sections: DraftSection[];
  approvals: { approver: string; reason: string }[]; approvers: string[]; ready: boolean; title_suggestion: string;
}
export interface DraftChoice { option: string; text?: string }
export interface DraftRecord {
  template_key: string; template_title: string; version_id: string | null; answers: Record<string, unknown>;
  sections: { number: number | null; key: string; heading: string; source: string; bank_clause_id: string | null; bank_clause_title: string | null;
    choice: string; approver: string | null; reason: string }[];
  approvals_needed: { approver: string; reason: string }[]; approvers: string[]; created_by: string | null; created_at: string;
}

// Tracker: objections, obligations, renewals and amendments
export interface AgreementRef { id: string; title: string; agreement_code: string; counterparty: string; status: string }
export interface ObjectionItem {
  id: string; text: string; clause_ref: string | null; source: "app" | "word" | "signoff"; step_name: string | null; raised_by: string; department: string | null;
  raised_at: string; status: "open" | "accepted" | "overruled" | "withdrawn"; days_open: number; owner: { id: string; full_name: string } | null;
  decision_note: string; decided_by: string | null; decided_at: string | null; discussion: { author: string; text: string; at: string }[];
  comment_id: string | null; agreement: AgreementRef; can_decide: boolean; can_withdraw: boolean; can_discuss: boolean;
}
export interface ObligationItem {
  id: string; title: string; kind: "obligation" | "deliverable" | "payment" | "report" | "notice"; party: "us" | "counterparty"; clause_ref: string | null;
  source_text: string | null; owner: { id: string; full_name: string } | null; due_date: string | null;
  recurrence: "none" | "monthly" | "quarterly" | "half_yearly" | "yearly"; status: "suggested" | "open" | "done" | "dismissed"; origin: string; note: string;
  overdue: boolean; days_left: number | null; last_done_at: string | null; last_done_by: string | null; agreement: AgreementRef; can_manage: boolean; can_complete: boolean;
}
export interface OpenCommentItem {
  id: string; comment_id: string; reviewer: string; department: string | null; text: string; clause_ref: string | null; status: string; is_mandatory: boolean;
  commented_at: string | null; can_mark: boolean; agreement: Omit<AgreementRef, "counterparty">;
}
export interface Cycle {
  id: string; cycle_number: number; reason: "renewal" | "amendment"; note: string; status: "open" | "approved" | "not_renewed" | "withdrawn";
  base_version: number | null; expiry_before: string | null; new_expiry_date: string | null; opened_by: string; opened_at: string;
  closed_by: string | null; closed_at: string | null; closing_note: string;
}
export interface RenewalView {
  state: "due" | "in_review" | "upcoming" | "not_renewing" | "ended" | "no_end_date"; decide_by: string | null; review_from: string | null;
  days_left: number | null; already_reviewed: boolean;
}
export interface RenewalItem extends RenewalView { id: string; agreement: Agreement; cycle: Cycle | null }

// Document repository
export interface RepoFolder { name: string; count: number; children: { name: string; count: number }[] }
export interface RepoFolders { group: "type" | "counterparty" | "brand" | "year"; total: number; folders: RepoFolder[] }
export interface RepoFile {
  version_id: string; version_number: number; label: string; is_current: boolean; is_signed_copy: boolean;
  file_name: string; file_kind: "docx" | "pdf"; size_bytes: number; uploaded_by: string | null; uploaded_at: string;
  agreement_id: string; agreement_code: string; title: string; agreement_type: string; counterparty: string; brands: string[];
  status: string; status_label: string; expiry_date: string | null; source: "created" | "uploaded";
}
