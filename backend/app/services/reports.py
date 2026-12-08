"""Report builders (structured data) and renderers (PDF / Excel)."""
from __future__ import annotations

import io
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequest
from app.models import (AISummary, Agreement, AgreementVersion, ApprovalRecord, ChecklistItem, ChecklistResult, CommentResolution,
                        Department, DocumentClause, ExtractedMetadata, ReviewAssignment, RiskFinding, TemplateDeviation,
                        TrackedChange, VersionComparison, WordComment)
from app.security.auth import agreement_access_filter

AGREEMENT_REPORTS = {"consolidated": "Consolidated AI Legal Review Report", "summary": "Document Summary Report",
                     "risk": "Risk Assessment Report", "missing_clauses": "Missing Clause Report",
                     "comparison": "Version Comparison Report", "comments": "Reviewer Comment Report",
                     "resolution": "Comment Resolution Report", "template_deviation": "Template Deviation Report",
                     "approval_history": "Approval History Report"}
PORTFOLIO_REPORTS = {"contract_expiry": "Contract Expiry Report", "department_performance": "Department Performance Report"}
DISCLAIMER = ("AI-generated findings and statuses are proposals for human legal review and are not legal conclusions. "
              "Items marked 'demo' were produced by deterministic demo logic because watsonx.ai is not configured.")


def _sec(heading, columns=None, rows=None, paragraphs=None):
    return {"heading": heading, "paragraphs": paragraphs or [], "table": {"columns": columns, "rows": rows} if columns else None}


def _fmt(v):
    if v is None:
        return "—"
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return str(v)


def _meta_section(db, ag: Agreement, v: AgreementVersion):
    rows = [["Agreement", ag.title], ["Agreement ID", ag.agreement_code], ["Type", ag.agreement_type],
            ["Counterparty", ag.counterparty], ["Department", ag.department.name if ag.department else "—"],
            ["Version", f"v{v.version_number} ({v.file.original_filename})"], ["Status", ag.status.replace("_", " ").title()],
            ["Risk score", f"{ag.risk_score} ({ag.risk_level})"], ["Effective date", _fmt(ag.effective_date)],
            ["Expiry date", _fmt(ag.expiry_date) + ("" if ag.dates_verified else " (unverified)")],
            ["Generated", datetime.now().strftime("%Y-%m-%d %H:%M")]]
    return _sec("Agreement metadata", ["Field", "Value"], rows)


def build_agreement_report(db: Session, ag: Agreement, kind: str, base_version_id=None) -> dict:
    if kind not in AGREEMENT_REPORTS:
        raise BadRequest("Unknown report type")
    v = db.get(AgreementVersion, ag.current_version_id)
    if not v:
        raise BadRequest("Agreement has no processed version")
    secs = [_meta_section(db, ag, v)]
    include = {kind} if kind != "consolidated" else set(AGREEMENT_REPORTS)
    if include & {"summary"}:
        s = db.scalar(select(AISummary).where(AISummary.version_id == v.id, AISummary.summary_type == "detailed"))
        if s:
            c = s.content
            paras = [f"Purpose: {c.get('purpose')}", f"Parties: {', '.join(c.get('parties', []))}"]
            for k in ("key_commercial_terms", "financial_commitments", "important_dates", "major_risks", "missing_clauses",
                      "legal_observations", "next_actions"):
                if c.get(k):
                    paras.append(f"{k.replace('_', ' ').title()}: " + "; ".join(map(str, c[k])))
            secs.append(_sec(f"Executive summary (mode: {s.mode})", paragraphs=paras))
        md = db.scalars(select(ExtractedMetadata).where(ExtractedMetadata.version_id == v.id)).all()
        secs.append(_sec("Extracted information", ["Field", "Value", "Source", "Clause", "Status"],
                         [[m.field_name.replace("_", " ").title(), (m.value or "Not found")[:200], (m.source_text or "—")[:160],
                           m.section_ref or "—", m.verification_status] for m in md]))
    if kind == "consolidated":
        cl = db.scalars(select(DocumentClause).where(DocumentClause.version_id == v.id).order_by(DocumentClause.order_index)).all()
        secs.append(_sec("Extracted clauses", ["Ref", "Title", "Category", "Excerpt"],
                         [[c.clause_ref, c.title, c.category, c.text[:220]] for c in cl]))
    if include & {"risk"}:
        fs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == v.id)).all()
        secs.append(_sec("Identified risks", ["Severity", "Risk", "Clause", "Reason", "Recommended action", "Review status", "Source"],
                         [[f.severity, f.title, (f.clause_text or "Clause absent")[:160], f.reason[:200], f.recommended_action[:160],
                           f.review_status, f"{f.origin} · clause {f.source_ref.get('clause_ref', '—')}"] for f in fs]))
        secs.append(_sec("Risk score breakdown", ["Finding", "Severity", "Weight", "Contribution", "Status"],
                         [[b["title"], b["severity"], b["weight"], b["contribution"], b["status"]] for b in (v.risk_breakdown or [])]))
    if include & {"missing_clauses"}:
        rs = db.execute(select(ChecklistResult, ChecklistItem).join(ChecklistItem, ChecklistItem.id == ChecklistResult.item_id)
                        .where(ChecklistResult.version_id == v.id).order_by(ChecklistItem.order_index)).all()
        secs.append(_sec("Checklist / missing clauses", ["Item", "Mandatory", "Status", "Explanation", "Recommendation"],
                         [[i.title, "Yes" if i.is_mandatory else "No", r.status.replace("_", " ").title(), r.explanation, r.recommendation or "—"]
                          for r, i in rs]))
    if include & {"comparison"}:
        comp = None
        if base_version_id:
            comp = db.scalar(select(VersionComparison).where(VersionComparison.base_version_id == base_version_id,
                                                             VersionComparison.target_version_id == v.id))
        comp = comp or db.scalar(select(VersionComparison).where(VersionComparison.target_version_id == v.id))
        if comp:
            s = comp.stats
            secs.append(_sec("Version differences", ["Change", "Clause", "Category", "Explanation"],
                             [[i.change_type.title(), f"{i.base_clause_ref or '—'} → {i.target_clause_ref or '—'}", i.category,
                               ((i.semantic_change or {}).get("ai_explanation") or (i.semantic_change or {}).get("explanation") or "Wording changed")[:240]]
                              for i in comp.items if i.change_type != "unchanged"],
                             [f"Total changes {s['total_changes']}: {s['added']} added, {s['deleted']} deleted, {s['modified']} modified, "
                              f"{s.get('moved', 0)} moved. New risks: {len(comp.risk_changes.get('new_risks', []))}."]))
        elif kind == "comparison":
            secs.append(_sec("Version differences", paragraphs=["No comparison is available — the agreement has a single version."]))
    if include & {"comments"}:
        cs = db.scalars(select(WordComment).where(WordComment.agreement_id == ag.id).order_by(WordComment.commented_at)).all()
        vnum = {x.id: x.version_number for x in ag.versions}
        secs.append(_sec("Reviewer comments", ["Version", "Reviewer", "Date", "Comment", "Referenced text", "Clause", "Word status", "Reply to"],
                         [[f"v{vnum.get(c.version_id)}", c.author, _fmt(c.commented_at), c.text[:200], (c.referenced_text or "—")[:120],
                           c.clause_ref or "—", {True: "Resolved", False: "Open", None: "Unknown"}[c.word_done],
                           "yes" if c.parent_id else ""] for c in cs if not c.carried_from_id]))
        tcs = db.scalars(select(TrackedChange).where(TrackedChange.version_id == v.id)).all()
        secs.append(_sec("Tracked changes retained in the current file", ["Type", "Author", "Date", "Text", "Clause"],
                         [[t.change_type, t.author, _fmt(t.changed_at), t.text[:160], t.clause_ref or "—"] for t in tcs]))
    if include & {"resolution"}:
        rs = db.scalars(select(CommentResolution).where(CommentResolution.agreement_id == ag.id,
                                                        CommentResolution.evaluated_version_id == v.id)).all()
        secs.append(_sec("Comment resolution (addressed and pending observations)",
                         ["Reviewer", "Comment", "Requested", "Revised clause", "AI status", "Explanation", "Confidence", "Human verification", "Word status"],
                         [[r.comment.author, r.comment.text[:160], r.requested_modification[:120], (r.revised_clause_text or "—")[:160],
                           r.ai_status, r.ai_explanation[:220], f"{round(r.confidence * 100)}%",
                           f"{r.human_status} — {r.human_reason}" if r.human_status else "Not verified", r.word_status] for r in rs]))
    if include & {"template_deviation"}:
        ds = db.scalars(select(TemplateDeviation).where(TemplateDeviation.version_id == v.id)).all()
        secs.append(_sec("Template deviations", ["Type", "Category", "Template", "Agreement", "Explanation", "Legal approval"],
                         [[d.deviation_type.replace("_", " "), d.clause_category, (d.template_text or "—")[:140], (d.actual_text or "—")[:140],
                           d.explanation[:200], "Required" if d.requires_legal_approval else "—"] for d in ds]))
    if include & {"approval_history"}:
        recs = db.scalars(select(ApprovalRecord).where(ApprovalRecord.agreement_id == ag.id).order_by(ApprovalRecord.created_at)).all()
        secs.append(_sec("Approval history", ["Date", "Actor", "Action", "From", "To", "Comment"],
                         [[_fmt(r.created_at), r.actor_name, r.action, r.from_status or "—", r.to_status or "—", r.comment[:160]] for r in recs]))
    return {"title": AGREEMENT_REPORTS[kind], "subtitle": f"{ag.title} ({ag.agreement_code})", "sections": secs, "disclaimer": DISCLAIMER}


def build_portfolio_report(db: Session, user, kind: str, days: int = 90) -> dict:
    q = select(Agreement).where(Agreement.is_archived.is_(False))
    f = agreement_access_filter(user)
    if f is not None:
        q = q.where(f)
    ags = db.scalars(q).all()
    if kind == "contract_expiry":
        lim = date.today() + timedelta(days=days)
        rows = sorted([a for a in ags if a.expiry_date and a.expiry_date <= lim], key=lambda a: a.expiry_date)
        return {"title": PORTFOLIO_REPORTS[kind], "subtitle": f"Expiring within {days} days", "disclaimer": DISCLAIMER, "sections": [
            _sec("Upcoming expirations", ["Agreement", "ID", "Counterparty", "Expiry", "Days left", "Renewal", "Notice deadline", "Verified"],
                 [[a.title, a.agreement_code, a.counterparty, _fmt(a.expiry_date), (a.expiry_date - date.today()).days,
                   a.renewal_type or "—", _fmt(a.termination_notice_deadline), "Yes" if a.dates_verified else "No"] for a in rows])]}
    if kind == "department_performance":
        depts = {d.id: d.name for d in db.scalars(select(Department)).all()}
        stats: dict = {}
        for a in ags:
            s = stats.setdefault(depts.get(a.department_id, "Unassigned"), {"total": 0, "approved": 0, "review": 0, "high": 0, "turn": []})
            s["total"] += 1
            s["approved"] += a.status == "approved"
            s["review"] += a.status in ("under_review", "assigned_for_legal_review", "awaiting_approval", "changes_requested", "re_analysis")
            s["high"] += a.risk_level == "High"
            appr = db.scalar(select(ApprovalRecord.created_at).where(ApprovalRecord.agreement_id == a.id, ApprovalRecord.action == "approved"))
            if appr:
                s["turn"].append((appr.replace(tzinfo=None) - a.created_at.replace(tzinfo=None)).total_seconds() / 86400)
        overdue = {}
        for r in db.scalars(select(ReviewAssignment).where(ReviewAssignment.status.in_(["pending", "in_progress"]))).all():
            if r.due_date and r.due_date < date.today():
                overdue[depts.get(r.agreement.department_id, "Unassigned")] = overdue.get(depts.get(r.agreement.department_id, "Unassigned"), 0) + 1
        return {"title": PORTFOLIO_REPORTS[kind], "subtitle": "All accessible agreements", "disclaimer": DISCLAIMER, "sections": [
            _sec("Department performance", ["Department", "Agreements", "In review", "Approved", "High risk", "Overdue tasks", "Avg. turnaround (days)"],
                 [[d, s["total"], s["review"], s["approved"], s["high"], overdue.get(d, 0),
                   round(sum(s["turn"]) / len(s["turn"]), 1) if s["turn"] else "—"] for d, s in sorted(stats.items())])]}
    raise BadRequest("Unknown report type")


# ------------------------------------------------------------------ renderers
def render_pdf(report: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=14 * mm,
                            title=report["title"])
    ss = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=ss["BodyText"], fontSize=7.5, leading=9.5)
    head = ParagraphStyle("head", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")  # noqa: E731
    story = [Paragraph(esc(report["title"]), ss["Title"]), Paragraph(esc(report.get("subtitle", "")), ss["Heading3"]),
             Paragraph(f"<i>{esc(report.get('disclaimer', ''))}</i>", cell), Spacer(1, 6)]
    width = landscape(A4)[0] - 28 * mm
    for s in report["sections"]:
        story.append(Paragraph(esc(s["heading"]), ss["Heading2"]))
        for p in s["paragraphs"]:
            story.append(Paragraph(esc(p), ss["BodyText"]))
        t = s.get("table")
        if t and t["columns"]:
            if not t["rows"]:
                story.append(Paragraph("<i>No records.</i>", cell))
                continue
            data = [[Paragraph(esc(c), head) for c in t["columns"]]] + [[Paragraph(esc(_fmt(x)), cell) for x in r] for r in t["rows"]]
            tbl = LongTable(data, colWidths=[width / len(t["columns"])] * len(t["columns"]), repeatRows=1)
            tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                                     ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E1")),
                                     ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                     ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")])]))
            story.append(tbl)
        story.append(Spacer(1, 8))
    doc.build(story)
    return buf.getvalue()


def render_xlsx(report: dict) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    wb = Workbook()
    ws0 = wb.active
    ws0.title = "Report"
    ws0.append([report["title"]])
    ws0.append([report.get("subtitle", "")])
    ws0.append([report.get("disclaimer", "")])
    ws0["A1"].font = Font(bold=True, size=14)
    used = {"Report"}
    for s in report["sections"]:
        name = "".join(ch for ch in s["heading"] if ch not in "[]:*?/\\")[:28] or "Section"
        while name in used:
            name = name[:26] + str(len(used))
        used.add(name)
        ws = wb.create_sheet(name)
        for p in s["paragraphs"]:
            ws.append([p])
        t = s.get("table")
        if t and t["columns"]:
            ws.append(t["columns"])
            hr = ws.max_row
            for c in ws[hr]:
                c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="0F172A")
            for r in t["rows"]:
                ws.append([_fmt(x) if not isinstance(x, (int, float)) else x for x in r])
            for i, col in enumerate(t["columns"], start=1):
                ws.column_dimensions[ws.cell(row=hr, column=i).column_letter].width = 28
            for row in ws.iter_rows(min_row=hr + 1):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
