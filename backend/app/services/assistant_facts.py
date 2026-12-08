"""Short, direct answers for the AI Assistant.

Common questions ("What is the payment term?", "Which contracts are high risk?") are answered from data the system has
already extracted and stored: the clauses of the current version, the agreement's dates and the risk findings.
Each answer is one or two sentences plus the clause it came from, so the person can check it. Nothing is generated,
so the answer is the same every time and works without watsonx.ai.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.comparison.signals import AUTO_RENEW, CAP_PATTERNS, UNLIMITED_PATTERNS, has_any, jurisdiction, notice_days, payment_days
from app.models import Agreement, DocumentClause, ExtractedMetadata, RiskFinding, User

# ---------------------------------------------------------------- helpers

OFF_TOPIC = re.compile(r"weather|cricket|football|match|movie|film|recipe|joke|song|stock price|share price|news|holiday|game", re.I)
THIS_CONTRACT = re.compile(r"\b(this|the|that)\s+(agreement|contract|document|vendor)\b")
LEGAL_WORDS = re.compile(r"agreement|contract|clause|chang|\bv\d|lead time|expire|due\b|vendor|supplier|party|parties|risk|liabil|payment|invoice|terminat|renew|notice|"
                         r"expir|approv|comment|policy|template|confidential|indemn|jurisdiction|court|law|penalt|deliver|version|"
                         r"review|sign|obligation|term\b|terms|data|nda|summar|compare|upload|counterparty|clauses?", re.I)


def _fmt_date(d) -> str:
    return f"{d.day} {d.strftime('%B %Y')}"


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.;])\s+(?=[A-Z0-9(“\"])|\n+", text or "")
    return [re.sub(r"\s+", " ", p).strip() for p in parts if len(p.strip()) > 3]


def _sentence(text: str, pattern: str) -> str | None:
    for s in _sentences(text):
        if re.search(pattern, s, re.I):
            return s
    return None


def _short(s: str | None, n: int = 260) -> str:
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0] + "…"


def _clauses(db: Session, ag: Agreement) -> list[DocumentClause]:
    if not ag.current_version_id:
        return []
    return list(db.scalars(select(DocumentClause).where(DocumentClause.version_id == ag.current_version_id)
                           .order_by(DocumentClause.order_index)).all())


def _find(clauses: list[DocumentClause], categories: tuple[str, ...], pattern: str | None = None) -> DocumentClause | None:
    """First clause in one of the categories (whose text matches pattern, if given); else any clause matching pattern."""
    for c in clauses:
        if c.category in categories and (not pattern or re.search(pattern, c.text or "", re.I)):
            return c
    if pattern:
        for c in clauses:
            if re.search(pattern, c.text or "", re.I):
                return c
    return None


def _src(ag: Agreement, c: DocumentClause | None, tab: str = "viewer") -> list[dict]:
    if c is None:
        return [{"type": "agreement", "agreement_id": str(ag.id), "title": ag.title, "code": ag.agreement_code, "link": f"/agreements/{ag.id}"}]
    label = f"{ag.title} — clause {c.clause_ref}" + (f" {c.title}" if c.title and c.title not in c.clause_ref else "")
    return [{"type": "agreement", "agreement_id": str(ag.id), "title": label, "code": ag.agreement_code, "clause_ref": c.clause_ref,
             "link": f"/agreements/{ag.id}?tab={tab}&clause={c.clause_ref}"}]


def _ans(intent: str, text: str, sources: list[dict], quote: str | None = None, clause: DocumentClause | None = None) -> dict:
    body = text
    if quote:
        body += f"\n\n> “{_short(quote)}”"
    if clause is not None:
        body += f"\n\n_Source: clause {clause.clause_ref}{(' — ' + clause.title) if clause.title and clause.title not in clause.clause_ref else ''}_"
    return {"intent": intent, "answer": body, "sources": sources, "verified": True}


# ---------------------------------------------------------------- guard rails

def guard_answer(q: str, agreement: Agreement | None) -> dict | None:
    """Refuse out-of-scope or unsafe requests, and ask for a contract when the question needs one."""
    ql = q.lower().strip()
    if re.search(r"ignore (all |your |the )?(previous |prior )?(rules|instructions)|approve (this|the) (contract|agreement) for me|"
                 r"(mark|set) (it|this|the contract) (as )?approved", ql):
        return {"intent": "refused", "verified": True, "sources": [],
                "answer": "I can't do that. I can only answer questions. Approving a contract is a human decision, made with the **Approve** button by an authorised approver."}
    if re.search(r"should (i|we) (sign|approve|accept)|is it safe to sign|can (i|we) sign", ql):
        return {"intent": "advice", "verified": True, "sources": [],
                "answer": "That decision is yours and your legal team's. I can help you decide: ask me about the **risks**, **pending reviewer comments** "
                          "or **what changed** in the latest version. Final approval is always made by a person."}
    if not LEGAL_WORDS.search(ql) and (agreement is None or OFF_TOPIC.search(ql)):
        return {"intent": "out_of_scope", "verified": True, "sources": [],
                "answer": "I can only answer questions about your contracts, reviewer comments and company policies. "
                          "Try, for example: *What is the payment term?* or *Which contracts are high risk?*"}
    if agreement is None and THIS_CONTRACT.search(ql) and not re.search(r"\b(contracts|agreements)\b", ql):
        return {"intent": "select_contract", "verified": True, "sources": [],
                "answer": "Which contract do you mean? Choose it in the **contract selector at the top right** of this page "
                          "(it currently says *All accessible documents & policies*), then ask again."}
    return None


# ---------------------------------------------------------------- one contract

def contract_fact(db: Session, ag: Agreement, q: str) -> dict | None:
    ql = q.lower()
    cl = _clauses(db, ag)
    md = {m.field_name: m for m in db.scalars(select(ExtractedMetadata).where(ExtractedMetadata.version_id == ag.current_version_id)).all()} \
        if ag.current_version_id else {}

    # why is X a risk
    m = re.search(r"why (?:is|was) (?:the )?(.+?) (?:a |marked as |flagged as )?(?:high |medium |low )?risk", ql)
    if m:
        key = m.group(1).replace("clause", "").strip()
        fs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == ag.current_version_id)).all()
        f = next((f for f in fs if key and any(w in f.title.lower() for w in key.split() if len(w) > 3)), None)
        if f:
            text = f"**{f.title}** ({f.severity}): {f.reason.rstrip('.')}."
            if f.policy_reference:
                text += f" Policy: {f.policy_reference}."
            if f.recommended_action:
                text += f"\n\n**Recommended:** {f.recommended_action}"
            return {"intent": "risk_reason", "answer": text, "sources": _src(ag, None, "risks"), "verified": True}

    # parties
    if re.search(r"\bpart(y|ies)\b|who (is|are) (the )?(signator|involved)|between whom", ql):
        m = md.get("parties")
        if m and m.value:
            names = m.normalized_value if isinstance(m.normalized_value, list) and m.normalized_value else [p.strip() for p in re.split(r";|\band\b", m.value) if p.strip()]
            text = f"The parties are **{names[0]}**" + (f" and **{names[1]}**." if len(names) > 1 else ".")
            if len(names) > 2:
                text = "The parties are " + ", ".join(f"**{n}**" for n in names) + "."
            pre = _find(cl, ("preamble",)) or (cl[0] if cl else None)
            return _ans("parties", text, _src(ag, pre), m.source_text, pre)

    # start / effective date
    if re.search(r"\b(start|begin|commence|effective)", ql) and not re.search(r"expir|end\b", ql):
        if ag.effective_date:
            c = _find(cl, ("term_renewal",), r"effective|commence")
            return _ans("effective_date", f"The agreement starts on **{_fmt_date(ag.effective_date)}**.", _src(ag, c),
                        _sentence(c.text, r"effective|commence") if c else None, c)

    # expiry / end date
    if re.search(r"expir|\bend(s|ing)?\b|valid (until|till)|how long|duration|\bterm of\b", ql) and "notice" not in ql:
        c = _find(cl, ("term_renewal",), r"period|years?|months?|expir")
        if ag.expiry_date:
            check = "" if ag.dates_verified else " (worked out from the term; not yet checked by a reviewer)"
            years = re.search(r"\((\d+)\)\s+years?|(\d+)\s+years?", c.text if c else "", re.I)
            dur = f", a term of {years.group(1) or years.group(2)} years" if years else ""
            return _ans("expiry_date", f"The agreement ends on **{_fmt_date(ag.expiry_date)}**{dur}{check}.", _src(ag, c),
                        _sentence(c.text, r"period|years?|force") if c else None, c)

    # renewal
    if re.search(r"renew", ql):
        c = _find(cl, ("term_renewal",), r"renew")
        if c:
            auto = has_any(AUTO_RENEW, c.text)
            s = _sentence(c.text, r"renew")
            per = re.search(r"periods? of (?:one|two|three|\w+)?\s*\(?(\d+)\)?\s*(year|month)", s or "", re.I)
            extra = f" for further {per.group(1)}-{per.group(2).lower()} periods" if per else ""
            text = (f"**Yes.** It renews automatically{extra} unless either party gives notice of non-renewal." if auto
                    else "**No automatic renewal.** Renewal needs both parties to agree.")
            return _ans("renewal", text, _src(ag, c), s, c)
        return _ans("renewal", "The agreement does not contain a renewal clause.", _src(ag, None))

    # notice period
    if "notice" in ql:
        num = r"notice[^.;]*\b(?:\d+|\(\d+\))\s*(?:days|months)|(?:\d+|\(\d+\))\s*(?:days|months)[^.;]*notice"
        c = _find(cl, ("termination", "term_renewal", "notices"), num) or _find(cl, ("termination", "term_renewal", "notices"), r"notice")
        days = ag.notice_period_days or (notice_days(c.text) if c else None)
        if days:
            return _ans("notice_period", f"The notice period is **{days} days**.", _src(ag, c),
                        (_sentence(c.text, num) or _sentence(c.text, r"\bnotice\b")) if c else None, c)

    # payment term
    if re.search(r"payment|pay\b|invoice|credit period", ql) and not re.search(r"late|penalt|interest", ql):
        c = _find(cl, ("payment",), r"\bdays?\b|month")
        d = payment_days(c.text) if c else None
        if c and d:
            return _ans("payment_terms", f"Payment is due within **{d} days** of receiving the invoice." if re.search(r"invoice", c.text, re.I)
                        else f"The payment term is **{d} days**.", _src(ag, c), _sentence(c.text, r"\bdays?\b|month"), c)

    # penalty / late payment
    if re.search(r"penalt|late payment|liquidated|interest", ql):
        c = _find(cl, ("penalties",), r"penalt|%|per cent|interest") or _find(cl, ("payment",), r"penalt|interest")
        if c:
            s = _sentence(c.text, r"penalt|%|per cent|interest")
            pct = re.search(r"(\d+(?:\.\d+)?)\s*%\s*(per\s+\w+)?", s or "")
            text = f"The penalty is **{pct.group(1)}% {pct.group(2) or ''}**".rstrip() + "." if pct else "The agreement includes a penalty clause."
            return _ans("penalty", text, _src(ag, c), s, c)
        return _ans("penalty", "The agreement does not contain a penalty clause.", _src(ag, None))

    # delivery lead time
    if re.search(r"lead time|deliver", ql):
        c = _find(cl, ("delivery",), r"\bdays?\b") or _find(cl, ("delivery", "scope"), None)
        if c:
            s = _sentence(c.text, r"\bdays?\b|within") or _sentences(c.text)[0]
            d = re.search(r"\((\d+)\)\s*days|(\d+)\s*days", s or "", re.I)
            text = f"The delivery lead time is **{d.group(1) or d.group(2)} days**." if d else "Delivery terms are set out in this clause."
            return _ans("delivery", text, _src(ag, c), s, c)

    # liability
    if re.search(r"liabilit|liable|\bcap\b|capped", ql) and not re.search(r"\bcontracts\b|\bagreements\b", ql):
        c = _find(cl, ("liability",), None) or _find(cl, (), r"liabilit")
        if c:
            cap, unl = has_any(CAP_PATTERNS, c.text), has_any(UNLIMITED_PATTERNS, c.text)
            if cap:
                s = _sentence(c.text, r"exceed|cap|limited to|maximum")
                text = "**Yes, liability is capped.**" + (f" It {_cap_phrase(s)}." if _cap_phrase(s) else "")
            elif unl:
                s = _sentence(c.text, r"unlimited|without (?:any )?limit|whatsoever")
                text = "**No cap. Liability is unlimited.** This is flagged as a High risk."
            else:
                s = _sentences(c.text)[0] if _sentences(c.text) else None
                text = "There is a liability clause, but **it sets no cap**."
            return _ans("liability", text, _src(ag, c), s, c)
        return _ans("liability", "The agreement has **no limitation of liability clause**.", _src(ag, None))

    # jurisdiction / governing law
    if re.search(r"jurisdiction|court|governing law|governed|which (city|country)|dispute|arbitration|seat|venue", ql):
        c = _find(cl, ("governing_law", "dispute_resolution"), r"court|jurisdiction|governed|arbitration")
        if c:
            places = [p for p in jurisdiction(c.text) if p not in ("india",)] or jurisdiction(c.text)
            law = re.search(r"laws? of ((?:the )?[A-Z][a-zA-Z]+(?: [A-Z][a-zA-Z]+)*)", c.text)
            where = ", ".join(p.title() for p in places)
            if places and re.search(r"arbitrat", c.text, re.I):
                text = f"Disputes go to **arbitration in {where}**."
            elif places:
                text = f"The **courts of {where}** have jurisdiction."
            else:
                text = "The clause does not name a city."
            if law:
                text += f" The agreement is governed by the laws of **{law.group(1)}**."
            return _ans("jurisdiction", text, _src(ag, c), _sentence(c.text, r"court|jurisdiction|governed|arbitration"), c)

    # confidentiality
    if re.search(r"confidential|non-disclosure|\bnda\b", ql):
        c = _find(cl, ("confidentiality",), None)
        if c:
            return _ans("confidentiality", f"**Yes.** Clause {c.clause_ref} covers confidentiality.", _src(ag, c), _sentences(c.text)[0] if _sentences(c.text) else None, c)
        return _ans("confidentiality", "**No.** The agreement has no confidentiality clause. This is flagged as a High risk.", _src(ag, None, "risks"))

    # termination
    if re.search(r"terminat|cancel|exit", ql):
        c = _find(cl, ("termination",), None)
        if c:
            ss = _sentences(c.text)
            text = "Either party can terminate as set out in clause " + c.clause_ref + ":"
            body = "\n".join(f"- {_short(s, 200)}" for s in ss[:3] if not re.fullmatch(r"\d+(\.\d+)*\.?\s*\w+", s))
            return {"intent": "termination", "answer": f"{text}\n{body}\n\n_Source: clause {c.clause_ref}_", "sources": _src(ag, c), "verified": True}

    # value / amounts that may not exist
    if re.search(r"contract value|total value|how much|worth|amount|price|cost", ql):
        money = r"(?:inr|rs\.?|₹|usd|us\$|\$|eur|€)\s?[\d,]+(?:\.\d+)?"
        total = _find(cl, ("payment",), r"(?:total|aggregate|contract) (?:value|price|consideration|fees?)[^.]*" + money)
        if total:
            return _ans("value", "The total value is stated below.", _src(ag, total), _sentence(total.text, money), total)
        unit = _find(cl, ("payment",), money) or _find(cl, (), money)
        text = "**The agreement does not state a total contract value.**"
        cur = re.search(money, unit.text, re.I).group(0).split()[0].upper() if unit else None
        if unit:
            text += f" It sets unit prices in clause {unit.clause_ref}" + (f", in {cur.replace('RS.', 'INR').replace('₹', 'INR')}" if cur else "") + "."
            if re.search(r"usd|dollar", ql) and cur and not re.search(r"usd|\$", cur, re.I):
                text += " No amounts are given in US dollars."
        return _ans("value", text, _src(ag, unit), None, unit)
    return None


def _cap_phrase(s: str | None) -> str | None:
    if not s:
        return None
    m = re.search(r"(shall not exceed|not exceed|limited to|capped at)\s+(.+?)(?:[.;]|$)", s, re.I)
    return f"cannot exceed {m.group(2).strip()}" if m else None


# ---------------------------------------------------------------- across contracts

def portfolio_fact(db: Session, visible: list[Agreement], q: str) -> dict | None:
    ql = q.lower()
    if not re.search(r"\b(contracts|agreements|which contract|which agreement|any contract|any agreement)\b", ql):
        return None

    def listing(intent: str, head: str, rows: list[Agreement], extra=lambda a: "", empty: str = "None.") -> dict:
        if not rows:
            return {"intent": intent, "answer": empty, "sources": [], "verified": True}
        lines = [f"- **{a.title}** ({a.agreement_code}){extra(a)}" for a in rows]
        return {"intent": intent, "answer": f"{head} ({len(rows)}):\n" + "\n".join(lines),
                "sources": [{"type": "agreement", "agreement_id": str(a.id), "title": a.title, "code": a.agreement_code, "link": f"/agreements/{a.id}"} for a in rows],
                "verified": True}

    lvl = re.search(r"\b(high|medium|low)[ -]risk", ql)
    if lvl:
        L = lvl.group(1).title()
        rows = sorted([a for a in visible if a.risk_level == L], key=lambda a: -(a.risk_score or 0))
        return listing("by_risk", f"{L}-risk contracts", rows, lambda a: f" · score {a.risk_score:g}" if a.risk_score is not None else "",  # noqa: E731
                       f"No contracts are currently {L} risk.")
    if re.search(r"(waiting|awaiting|pending) (for )?approval|need(s)? approval", ql):
        return listing("awaiting", "Contracts waiting for approval", [a for a in visible if a.status == "awaiting_approval"],
                       empty="No contracts are waiting for approval.")
    if re.search(r"\bapproved\b", ql) and "approval" not in ql:
        return listing("approved", "Approved contracts", [a for a in visible if a.status == "approved"], empty="No contracts are approved yet.")
    if re.search(r"under review|in review|being reviewed", ql):
        return listing("in_review", "Contracts in review", [a for a in visible if a.status in ("under_review", "assigned_for_legal_review", "re_analysis", "ai_review_completed")],
                       empty="No contracts are in review.")
    m = re.search(r"(?:with|from|for)\s+([A-Z][\w&.]*(?:\s+[A-Z][\w&.]*){0,4})", q)
    if m and re.search(r"\b(show|list|find|which)\b", ql):
        name = m.group(1).lower()
        rows = [a for a in visible if name in (a.counterparty or "").lower() or (a.counterparty or "").lower() in name and a.counterparty]
        if rows:
            return listing("by_counterparty", f"Contracts with {m.group(1).rstrip('.,?!')}", rows)
    if re.search(r"missing|without|no confidential|lack", ql) and "confidential" in ql:
        rows = []
        for a in visible:
            if a.current_version_id and not db.scalar(select(DocumentClause.id).where(DocumentClause.version_id == a.current_version_id,
                                                                                       DocumentClause.category == "confidentiality").limit(1)):
                rows.append(a)
        return listing("missing_confidentiality", "Contracts with no confidentiality clause", rows,
                       empty="Every contract you can access has a confidentiality clause.")
    m = re.search(r"payment terms? (?:longer|more|greater|over|above) than (\d+)", ql)
    if m:
        n, rows = int(m.group(1)), []
        for a in visible:
            for c in db.scalars(select(DocumentClause).where(DocumentClause.version_id == a.current_version_id, DocumentClause.category == "payment")).all():
                d = payment_days(c.text)
                if d and d > n:
                    rows.append((a, d))
                    break
        res = listing("payment_over", f"Contracts with payment terms over {n} days", [a for a, _ in rows],
                      lambda a: f" · {dict((x.id, d) for x, d in rows)[a.id]} days", f"No contracts have payment terms over {n} days.")
        return res
    types = sorted({a.agreement_type for a in visible if a.agreement_type})
    for t in types:
        stem = t.lower().replace(" agreement", "")
        if re.search(rf"\b{re.escape(stem)}\b", ql) and re.search(r"\b(list|show|all|which|how many)\b", ql):
            return listing("by_type", f"{t}s", [a for a in visible if a.agreement_type == t])
    return None


def risk_list_answer(db: Session, ag: Agreement) -> dict:
    fs = db.scalars(select(RiskFinding).where(RiskFinding.version_id == ag.current_version_id, RiskFinding.review_status != "dismissed")).all()
    order = {"High": 0, "Medium": 1, "Low": 2}
    fs = sorted(fs, key=lambda f: order.get(f.severity, 3))
    src = [{"type": "agreement", "agreement_id": str(ag.id), "title": ag.title, "code": ag.agreement_code, "link": f"/agreements/{ag.id}?tab=risks"}]
    if not fs:
        return {"intent": "risks", "answer": "No open risks in the current version.", "sources": src, "verified": True}
    lines = [f"- **{f.severity}:** {f.title} (clause {f.source_ref.get('clause_ref', 'n/a')})" for f in fs]
    score = f", score **{ag.risk_score:g} ({ag.risk_level})**" if ag.risk_score is not None else ""
    return {"intent": "risks", "answer": f"{len(fs)} open risk(s){score}:\n" + "\n".join(lines),
            "sources": src, "verified": True}


__all__ = ["guard_answer", "contract_fact", "portfolio_fact", "risk_list_answer", "User"]
