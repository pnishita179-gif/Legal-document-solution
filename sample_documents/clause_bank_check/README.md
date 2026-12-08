# Try the clause bank check

`cmo_draft_from_manufacturer.docx` is a fictional first draft of a contract manufacturing agreement, as a manufacturer
might send it. It was written so that every result type appears once you upload it.

1. **Library → Clause bank.** Set the document type filter to *Contract Manufacturing Agreement*. Each clause shows
   the preferred wording (green), fallback wording with its approver (amber), red lines (red) and guidance.
   Clauses marked *Starter* came with the system. Legal should review them and edit them to the Company's position.
2. **Upload** `cmo_draft_from_manufacturer.docx` as a new agreement. Choose the type *Contract Manufacturing Agreement*
   or leave it on "Detect automatically".
3. Open it and go to **Risks → Clause bank check**. You should see:

| Result | Clauses |
|---|---|
| Red line | Limitation of liability (recall costs inside the cap), Governing law (laws of England) |
| Missing | Pharmacovigilance, Licences and regulatory inspections, Indemnity for manufacturing defects |
| Different wording | Change control, Audit rights |
| Fallback (needs approval) | Batch release (Head of Quality Assurance), Product recall (Head of Legal) |
| Preferred | Quality and GMP, Confidentiality, Termination |

4. **Change the bank and check again.** In the clause bank, edit *Audit rights* and add this as a fallback with
   approver *Head of Quality Assurance*:
   `The Company may audit the site once every two (2) years on sixty (60) days' written notice.`
   Approve the new version, then reopen the check. Audit rights now shows **Fallback** instead of *Different wording*.

The check does not use AI, so it gives the same result every time.
