"""Fictional demonstration agreements. All parties other than the company name are invented; none are real contracts."""
from __future__ import annotations

from app.utils.docx_builder import DocxBuilder

BANNER = "FICTIONAL DEMONSTRATION DOCUMENT — generated for Legal Document Intelligence Solution. Not a real agreement."
COMPANY = "Corona Remedies Limited"
APEX = "Apex Pharma Logistics Private Limited"
APEX_REV = "Apex Legal Team"
FIN, LEG, PRO = ("Priya Sharma", "PS"), ("Arjun Mehta", "AM"), ("Rahul Verma", "RV")


def _apex_preamble(b: DocxBuilder, date_text: str):
    b.title_para("LOGISTICS AND WAREHOUSING SERVICES AGREEMENT")
    b.para(BANNER)
    b.para(f"This Logistics and Warehousing Services Agreement (the “Agreement”) is entered into on {date_text} between "
           f"{COMPANY}, a company incorporated under the Companies Act, 2013 (the “Company”), and {APEX}, a company "
           "incorporated under the Companies Act, 2013 (the “Vendor”).")


def apex_v1() -> bytes:
    """Scenario 2/3 baseline: 60-day payment, uncapped liability, no termination clause, vague delivery; reviewer comments."""
    D1, D2, D3 = "2026-01-12T09:15:00Z", "2026-01-12T11:40:00Z", "2026-01-13T10:05:00Z"
    b = DocxBuilder(title="Logistics and Warehousing Services Agreement — v1")
    _apex_preamble(b, "5 January 2026")
    b.heading("1. Definitions")
    b.para("1.1 “Services” means the logistics, warehousing and distribution services described in Schedule A.")
    b.heading("2. Term")
    b.para(("cs", "2"), "2.1 This Agreement shall be effective from 1 February 2026 and shall remain in force for a period of two (2) years from the Effective Date.", ("ce", "2"))
    b.heading("3. Scope of Services")
    b.para("3.1 The Vendor shall provide temperature-controlled warehousing and transportation of pharmaceutical products as set out in Schedule A.")
    b.heading("4. Delivery Responsibilities")
    b.para(("cs", "4"), "4.1 The Vendor shall deliver the goods as agreed between the parties from time to time.", ("ce", "4"))
    b.heading("5. Payment Terms")
    b.para("5.1 The Company shall pay all undisputed invoices ", ("cs", "0", "1"), "within sixty (60) days", ("ce", "0", "1"), " of receipt of a valid invoice.")
    b.para("5.2 All amounts are exclusive of applicable GST.")
    b.heading("6. Limitation of Liability")
    b.para(("cs", "3"), "6.1 Each party shall be liable for all losses arising from this Agreement without limitation.", ("ce", "3"))
    b.heading("7. Indemnification")
    b.para("7.1 The Company shall indemnify the Vendor against all claims arising out of this Agreement.")
    b.heading("8. Confidentiality")
    b.para("8.1 Each party shall keep confidential all information received from the other party and shall not disclose it to any third "
           "party without prior written consent, during the term and for three (3) years thereafter.")
    b.heading("9. Governing Law and Dispute Resolution")
    b.para("9.1 This Agreement shall be governed by the laws of India. Any dispute shall be referred to arbitration seated in Ahmedabad, "
           "and the courts at Ahmedabad shall have exclusive jurisdiction.")
    b.heading("10. General")
    b.para("10.1 No amendment to this Agreement shall be valid unless made in writing and signed by both parties.")
    b.para("10.2 This Agreement constitutes the entire agreement between the parties.")
    b.heading("Schedule A — Services and Rates")
    b.table([[["Service"], ["Rate"]],
             [["Cold-chain storage (per pallet per month)"], [("cs", "5"), "INR 1,850", ("ce", "5")]],
             [["Line-haul transport (per km)"], ["INR 42"]]])
    b.comment("0", FIN[0], FIN[1], D1, "Change payment from 60 days to 30 days.")
    b.comment("1", LEG[0], LEG[1], D2, "Agreed — this aligns with the treasury policy.", parent="0")
    b.comment("2", LEG[0], LEG[1], D2, "Add a termination clause.")
    b.comment("3", LEG[0], LEG[1], D2, "Introduce a reasonable liability cap.")
    b.comment("4", PRO[0], PRO[1], D3, "Clarify vendor delivery responsibilities.")
    b.comment("5", FIN[0], FIN[1], D1, "Confirm these rates are exclusive of GST.")
    return b.build()


def apex_v2() -> bytes:
    """Scenario 2/3 revision from the vendor with tracked changes; some comments retained (one marked resolved in Word)."""
    T = "2026-02-20T14:30:00Z"
    D1, D3, D4 = "2026-01-12T09:15:00Z", "2026-01-13T10:05:00Z", "2026-02-21T08:45:00Z"
    b = DocxBuilder(title="Logistics and Warehousing Services Agreement — v2 (vendor mark-up)")
    _apex_preamble(b, "5 January 2026")
    b.heading("1. Definitions")
    b.para("1.1 “Services” means the logistics, warehousing and distribution services described in Schedule A.")
    b.heading("2. Term")
    b.para("2.1 This Agreement shall be effective from 1 February 2026 and shall remain in force for a period of two (2) years from the ",
           ("fmt", "Effective Date", APEX_REV, T), ".")
    b.heading("3. Scope of Services")
    b.para("3.1 The Vendor shall provide temperature-controlled warehousing and transportation of pharmaceutical products as set out in Schedule A.")
    b.heading("4. Delivery Responsibilities")
    b.para(("cs", "4", "6"), "4.1 The Vendor shall deliver the goods as agreed between the parties from time to time.", ("ce", "4", "6"))
    b.heading("5. Payment Terms")
    b.para("5.1 The Company shall pay all undisputed invoices ", ("cs", "0"), "within ", ("del", "sixty (60)", APEX_REV, T),
           ("ins", "thirty (30)", APEX_REV, T), " days", ("ce", "0"), " of receipt of a valid invoice.")
    b.para("5.2 All amounts are exclusive of applicable GST.")
    b.heading("6. Limitation of Liability")
    b.para("6.1 Each party shall be liable for ", ("del", "all losses", APEX_REV, T), ("ins", "direct losses", APEX_REV, T),
           " arising from this Agreement", ("del", " without limitation", APEX_REV, T), ".")
    b.heading("7. Indemnification")
    b.para("7.1 ", ("del", "The Company shall indemnify the Vendor against all claims arising out of this Agreement.", APEX_REV, T),
           ("ins", "Each party shall indemnify the other party against third-party claims arising from its breach of this Agreement.", APEX_REV, T))
    b.heading("8. Confidentiality")
    b.para("8.1 Each party shall keep confidential all information received from the other party and shall not disclose it to any third "
           "party without prior written consent, during the term and for three (3) years thereafter.")
    b.heading("9. Governing Law and Dispute Resolution")
    b.para("9.1 This Agreement shall be governed by the laws of India. Any dispute shall be referred to arbitration seated in Ahmedabad, "
           "and the courts at Ahmedabad shall have exclusive jurisdiction.")
    b.para(("ins", "10. Termination", APEX_REV, T), style="Heading1")
    b.para(("cs", "7"), ("ins", "10.1 Either party may terminate this Agreement for convenience by giving ninety (90) days’ prior written notice to the other party.", APEX_REV, T), ("ce", "7"))
    b.para(("ins", "10.2 Either party may terminate this Agreement immediately by written notice if the other party commits a material breach "
                   "that is not remedied within thirty (30) days of notice of the breach.", APEX_REV, T))
    b.heading(("11. General"))
    b.para(("move_from", "10.1 No amendment to this Agreement shall be valid unless made in writing and signed by both parties.", APEX_REV, T, "move1"))
    b.para("11.1 This Agreement constitutes the entire agreement between the parties.")
    b.para(("move_to", "11.2 No amendment to this Agreement shall be valid unless made in writing and signed by both parties.", APEX_REV, T, "move1"))
    b.heading("Schedule A — Services and Rates")
    b.table([[["Service"], ["Rate"]],
             [["Cold-chain storage (per pallet per month)"], ["INR 1,850"]],
             [["Line-haul transport (per km)"], ["INR 42"]]])
    # retained Word comments: finance comment resolved in Word by the vendor; procurement comment still open with a vendor reply
    b.comment("0", FIN[0], FIN[1], D1, "Change payment from 60 days to 30 days.", done=True)
    b.comment("4", PRO[0], PRO[1], D3, "Clarify vendor delivery responsibilities.")
    b.comment("6", APEX_REV, "ALT", T, "Delivery obligations are covered by Schedule A.", parent="4")
    b.comment("7", LEG[0], LEG[1], D4, "Check the 90-day termination notice against company policy.")
    return b.build()


def apex_v3() -> bytes:
    """Scenario 4: payment reverts to 60 days, auto-renewal and Singapore jurisdiction introduced, conflicting comments."""
    D5, D6 = "2026-03-16T09:30:00Z", "2026-03-16T12:10:00Z"
    b = DocxBuilder(title="Logistics and Warehousing Services Agreement — v3")
    _apex_preamble(b, "5 January 2026")
    b.heading("1. Definitions")
    b.para("1.1 “Services” means the logistics, warehousing and distribution services described in Schedule A.")
    b.heading("2. Term")
    b.para("2.1 This Agreement shall be effective from 1 February 2026 and shall remain in force for a period of two (2) years from the Effective Date, "
           "and shall automatically renew for successive periods of one (1) year unless either party gives notice of non-renewal at least "
           "sixty (60) days before expiry.")
    b.heading("3. Scope of Services")
    b.para("3.1 The Vendor shall provide temperature-controlled warehousing and transportation of pharmaceutical products as set out in Schedule A.")
    b.heading("4. Delivery Responsibilities")
    b.para("4.1 The Vendor shall deliver the goods as agreed between the parties from time to time.")
    b.heading("5. Payment Terms")
    b.para("5.1 The Company shall pay all undisputed invoices ", ("cs", "8", "9"), "within sixty (60) days", ("ce", "8", "9"), " of receipt of a valid invoice.")
    b.para("5.2 All amounts are exclusive of applicable GST.")
    b.heading("6. Limitation of Liability")
    b.para("6.1 Each party shall be liable for direct losses arising from this Agreement.")
    b.heading("7. Indemnification")
    b.para("7.1 Each party shall indemnify the other party against third-party claims arising from its breach of this Agreement.")
    b.heading("8. Confidentiality")
    b.para("8.1 Each party shall keep confidential all information received from the other party and shall not disclose it to any third "
           "party without prior written consent, during the term and for three (3) years thereafter.")
    b.heading("9. Governing Law and Dispute Resolution")
    b.para("9.1 This Agreement shall be governed by the laws of Singapore. Any dispute shall be referred to arbitration seated in Singapore, "
           "and the courts of Singapore shall have exclusive jurisdiction.")
    b.heading("10. Termination")
    b.para("10.1 Either party may terminate this Agreement for convenience by giving ninety (90) days’ prior written notice to the other party.")
    b.para("10.2 Either party may terminate this Agreement immediately by written notice if the other party commits a material breach "
           "that is not remedied within thirty (30) days of notice of the breach.")
    b.heading("11. General")
    b.para("11.1 This Agreement constitutes the entire agreement between the parties.")
    b.para("11.2 No amendment to this Agreement shall be valid unless made in writing and signed by both parties.")
    b.heading("Schedule A — Services and Rates")
    b.table([[["Service"], ["Rate"]], [["Cold-chain storage (per pallet per month)"], ["INR 1,850"]], [["Line-haul transport (per km)"], ["INR 42"]]])
    b.comment("8", FIN[0], FIN[1], D5, "Payment must be within 30 days as per treasury policy.")
    b.comment("9", PRO[0], PRO[1], D6, "Vendor requires payment within 60 days; please accept 60 days.")
    return b.build()


def novapack() -> bytes:
    """Scenario 1: unlimited liability, 60-day payment, excessive penalty, no confidentiality / data protection / force majeure."""
    b = DocxBuilder(title="Packaging Materials Supply Agreement")
    b.title_para("PACKAGING MATERIALS SUPPLY AGREEMENT")
    b.para(BANNER)
    b.para(f"This Packaging Materials Supply Agreement is made on 18 February 2026 between {COMPANY}, having its registered office in Mumbai "
           "(the “Company”), and NovaPack Industries Private Limited, having its registered office in Vapi (the “Supplier”).")
    b.heading("1. Supply of Materials")
    b.para("1.1 The Supplier shall supply blister foils, cartons and labels in accordance with purchase orders issued by the Company.")
    b.heading("2. Term")
    b.para("2.1 This Agreement shall be effective from 1 March 2026 and shall remain in force for a period of one (1) year.")
    b.heading("3. Delivery")
    b.para("3.1 The Supplier shall deliver materials to the Company’s plant in Ahmedabad within fourteen (14) days of each purchase order, "
           "and risk shall pass on delivery.")
    b.heading("4. Payment Terms")
    b.para("4.1 The Company shall pay each invoice within sixty (60) days of the invoice date.")
    b.heading("5. Liability")
    b.para("5.1 The Company shall be liable for all losses, damages and expenses of any kind whatsoever suffered by the Supplier in connection "
           "with this Agreement, without any limitation.")
    b.heading("6. Indemnification")
    b.para("6.1 The Company shall indemnify and hold harmless the Supplier against all claims, losses and costs arising out of this Agreement.")
    b.heading("7. Late Payment Penalty")
    b.para("7.1 In the event of any delay in payment, the Company shall pay a penalty of 5% per week of the outstanding amount.")
    b.heading("8. Termination")
    b.para("8.1 The Supplier may terminate this Agreement by giving thirty (30) days’ written notice. The Company may terminate only for "
           "material breach by the Supplier.")
    b.heading("9. Governing Law")
    b.para("9.1 This Agreement shall be governed by the laws of India and the courts at Mumbai shall have exclusive jurisdiction.")
    return b.build()


def distribution() -> bytes:
    b = DocxBuilder(title="Product Distribution Agreement")
    b.title_para("PRODUCT DISTRIBUTION AGREEMENT")
    b.para(BANNER)
    b.para(f"This Product Distribution Agreement is made on 10 December 2025 between {COMPANY} (the “Company”), and MedReach "
           "Distributors LLP (the “Distributor”).")
    b.heading("1. Appointment")
    b.para("1.1 The Company appoints the Distributor as a non-exclusive distributor of the Products in the State of Gujarat.")
    b.heading("2. Term")
    b.para("2.1 This Agreement shall be effective from 20 December 2025 and shall remain in force for a period of one (1) year.")
    b.heading("3. Payment Terms")
    b.para("3.1 The Distributor shall pay each invoice within thirty (30) days of the invoice date.")
    b.heading("4. Limitation of Liability")
    b.para("4.1 The aggregate liability of either party under this Agreement shall not exceed the total fees paid in the twelve (12) months "
           "preceding the claim.")
    b.heading("5. Confidentiality")
    b.para("5.1 Each party shall keep confidential all information received from the other party.")
    b.heading("6. Data Protection")
    b.para("6.1 Each party shall process personal data only in accordance with the Digital Personal Data Protection Act, 2023 and shall notify "
           "the other party of any personal data breach without undue delay.")
    b.heading("7. Termination")
    b.para("7.1 Either party may terminate this Agreement by giving sixty (60) days’ written notice.")
    b.heading("8. Indemnification")
    b.para("8.1 Each party shall indemnify the other party against third-party claims arising from its breach of this Agreement.")
    b.heading("9. Force Majeure")
    b.para("9.1 Neither party shall be liable for failure to perform caused by events beyond its reasonable control.")
    b.heading("10. Governing Law and Dispute Resolution")
    b.para("10.1 This Agreement shall be governed by the laws of India. Disputes shall be resolved by arbitration seated in Ahmedabad.")
    return b.build()


def it_services() -> bytes:
    b = DocxBuilder(title="IT Support Services Agreement")
    b.title_para("IT SUPPORT SERVICES AGREEMENT")
    b.para(BANNER)
    b.para(f"This IT Support Services Agreement is made on 2 January 2025 between {COMPANY} (the “Company”), and CloudNova Systems "
           "Private Limited (the “Service Provider”).")
    b.heading("1. Services")
    b.para("1.1 The Service Provider shall provide helpdesk, infrastructure monitoring and incident response services described in the Statement of Work.")
    b.heading("2. Term and Renewal")
    b.para("2.1 This Agreement shall be effective from 15 January 2025 and shall remain in force for a period of two (2) years, and shall "
           "automatically renew for successive one (1) year terms unless terminated by either party.")
    b.heading("3. Fees and Payment")
    b.para("3.1 The Company shall pay a monthly fee of INR 4,50,000 within forty-five (45) days of receipt of a valid invoice.")
    b.heading("4. Limitation of Liability")
    b.para("4.1 The aggregate liability of the Service Provider shall not exceed the fees paid in the six (6) months preceding the claim.")
    b.heading("5. Confidentiality")
    b.para("5.1 The Service Provider shall keep confidential all Company information and shall not disclose it to any third party.")
    b.heading("6. Data Protection")
    b.para("6.1 The Service Provider shall process personal data only on the Company’s documented instructions.")
    b.heading("7. Termination")
    b.para("7.1 The Company may terminate this Agreement by giving ninety (90) days’ written notice.")
    b.heading("8. Governing Law")
    b.para("8.1 This Agreement shall be governed by the laws of India and the courts at Mumbai shall have exclusive jurisdiction.")
    return b.build()


def vendor_template() -> bytes:
    b = DocxBuilder(title="Standard Vendor Agreement (Approved Template)")
    b.title_para("STANDARD VENDOR AGREEMENT")
    b.para("APPROVED COMPANY TEMPLATE — FICTIONAL DEMONSTRATION CONTENT")
    b.para(f"This Vendor Agreement is entered into between {COMPANY} (the “Company”) and [Vendor Name] (the “Vendor”).")
    b.heading("1. Scope of Services")
    b.para("1.1 The Vendor shall provide the goods and services described in the Schedule in accordance with agreed specifications and service levels.")
    b.heading("2. Delivery Responsibilities")
    b.para("2.1 The Vendor shall deliver to the delivery location specified in each purchase order, within the agreed lead time, and shall bear "
           "risk until delivery is accepted by the Company.")
    b.heading("3. Payment Terms")
    b.para("3.1 The Company shall pay all undisputed invoices within thirty (30) days of receipt of a valid invoice.")
    b.heading("4. Limitation of Liability")
    b.para("4.1 The aggregate liability of each party under this Agreement shall not exceed the total fees paid or payable in the twelve (12) "
           "months preceding the claim, except for breach of confidentiality, fraud or wilful misconduct.")
    b.heading("5. Indemnification")
    b.para("5.1 The Vendor shall indemnify the Company against third-party claims arising from the Vendor’s breach, negligence or "
           "infringement of intellectual property rights.")
    b.heading("6. Confidentiality")
    b.para("6.1 Each party shall keep confidential all information received from the other party and use it only for the purposes of this Agreement.")
    b.heading("7. Data Protection")
    b.para("7.1 The Vendor shall comply with the Digital Personal Data Protection Act, 2023 and notify the Company of any personal data breach within 72 hours.")
    b.heading("8. Termination")
    b.para("8.1 Either party may terminate this Agreement by giving sixty (60) days’ written notice, or immediately for an unremedied material breach.")
    b.heading("9. Force Majeure")
    b.para("9.1 Neither party shall be liable for delay caused by events beyond its reasonable control, provided it notifies the other party promptly.")
    b.heading("10. Governing Law and Dispute Resolution")
    b.para("10.1 This Agreement shall be governed by the laws of India. Disputes shall be resolved by arbitration seated in Ahmedabad.")
    return b.build()


NDA_TEXT = [
    ("MUTUAL NON-DISCLOSURE AGREEMENT", True),
    (BANNER, False),
    (f"This Mutual Non-Disclosure Agreement is made on 3 March 2026 between {COMPANY} (the “Company”), and BioSynth Research "
     "Labs Private Limited (the “Recipient”).", False),
    ("1. Purpose", True),
    ("1.1 The parties wish to evaluate a potential collaboration on stability testing of oral solid dosage formulations.", False),
    ("2. Confidentiality", True),
    ("2.1 Each party shall keep confidential all Confidential Information disclosed by the other party and use it solely for the Purpose.", False),
    ("3. Term", True),
    ("3.1 This Agreement shall be effective from 3 March 2026 and shall remain in force for a period of two (2) years.", False),
    ("4. Termination", True),
    ("4.1 Either party may terminate this Agreement by giving thirty (30) days’ written notice.", False),
    ("5. Data Protection", True),
    ("5.1 No personal data shall be shared under this Agreement without a separate data processing agreement.", False),
    ("6. Governing Law", True),
    ("6.1 This Agreement shall be governed by the laws of India and the courts at Ahmedabad shall have exclusive jurisdiction.", False),
]


def nda_pdf() -> bytes:
    import pymupdf as fitz

    doc = fitz.open()
    page = doc.new_page()
    y = 60
    for text, heading in NDA_TEXT:
        size = 13 if heading else 10.5
        rect = fitz.Rect(56, y, 540, y + 200)
        h = page.insert_textbox(rect, text, fontsize=size, fontname="hebo" if heading else "helv")
        used = 200 - h if h > 0 else 40
        y += used + 10
        if y > 760:
            page = doc.new_page()
            y = 60
    doc.set_metadata({"title": "Mutual Non-Disclosure Agreement (Demo)", "author": "Legal Document Intelligence Solution demo generator"})
    return doc.tobytes()


def scanned_pdf() -> bytes:
    """Image-only PDF (no text layer) to exercise OCR."""
    import pymupdf as fitz

    src = fitz.open()
    page = src.new_page()
    lines = ["CLINICAL COURIER SERVICES AGREEMENT", BANNER,
             f"This Clinical Courier Services Agreement is made on 9 April 2026 between {COMPANY} (the Company), and SwiftMed Couriers "
             "Private Limited (the Courier).",
             "1. Services", "1.1 The Courier shall transport clinical samples between sites within 24 hours of collection.",
             "2. Payment Terms", "2.1 The Company shall pay each invoice within thirty (30) days of receipt.",
             "3. Limitation of Liability", "3.1 The liability of the Courier shall not exceed INR 10,00,000 per consignment.",
             "4. Governing Law", "4.1 This Agreement shall be governed by the laws of India."]
    y = 60
    for i, line in enumerate(lines):
        h = page.insert_textbox(fitz.Rect(56, y, 540, y + 120), line, fontsize=12 if i in (0, 3, 5, 7, 9) else 10.5,
                                fontname="hebo" if i in (0, 3, 5, 7, 9) else "helv")
        y += (120 - h if h > 0 else 30) + 12
    pix = page.get_pixmap(dpi=150, colorspace=fitz.csGRAY)
    out = fitz.open()
    p2 = out.new_page(width=page.rect.width, height=page.rect.height)
    p2.insert_image(p2.rect, stream=pix.tobytes("jpg", jpg_quality=70))
    return out.tobytes()


# ---------------------------------------------------------------- upload test pair (not seeded; for manual testing)
SUNRISE = "Sunrise Fine Chemicals Private Limited"
SUN_REV = "Sunrise Legal"


def _sunrise_common_head(b: DocxBuilder):
    b.title_para("RAW MATERIAL SUPPLY AGREEMENT")
    b.para(BANNER)
    b.para(f"This Raw Material Supply Agreement (the “Agreement”) is entered into on 2 November 2026 between {COMPANY}, "
           "a company incorporated under the Companies Act, 2013 (the “Company”), and "
           f"{SUNRISE}, a company incorporated under the Companies Act, 2013 (the “Vendor”).")
    b.heading("1. Definitions")
    b.para("1.1 “Materials” means the active pharmaceutical ingredients and excipients listed in Schedule A.")
    b.heading("2. Term and Renewal")
    b.para("2.1 This Agreement shall be effective from 1 December 2026 and shall remain in force for a period of three (3) years "
           "from the Effective Date. Thereafter it shall automatically renew for successive periods of one (1) year unless either "
           "party gives written notice of non-renewal.")
    b.heading("3. Supply of Materials")
    b.para("3.1 The Vendor shall supply the Materials in accordance with the specifications in Schedule A and each purchase order issued by the Company.")


def _sunrise_common_tail(b: DocxBuilder, rates_comment: bool):
    b.heading("10. Data Protection")
    b.para("10.1 Each party shall process any personal data received under this Agreement in compliance with the Digital Personal Data Protection Act, 2023.")
    b.heading("11. Force Majeure")
    b.para("11.1 Neither party shall be liable for any delay caused by force majeure events beyond its reasonable control, provided it notifies the other party promptly.")
    b.heading("12. Termination")
    b.para("12.1 Either party may terminate this Agreement by giving sixty (60) days’ prior written notice to the other party.")
    b.heading("13. Indemnification")
    b.para("13.1 Each party shall indemnify the other party against third-party claims arising from its breach of this Agreement.")


def sunrise_v1() -> bytes:
    """Upload test, version 1: six reviewer comments and several risks (unlimited liability, no confidentiality,
    excessive penalty, 45-day payment, Singapore jurisdiction, automatic renewal)."""
    F, L, P = "2026-11-10T09:30:00Z", "2026-11-10T12:10:00Z", "2026-11-11T10:20:00Z"
    b = DocxBuilder(title="Raw Material Supply Agreement — v1 (Company draft with reviewer comments)")
    _sunrise_common_head(b)
    b.heading("4. Delivery Responsibilities")
    b.para(("cs", "4"), "4.1 The Vendor shall deliver each order to the Company’s plant at Ahmedabad within fifteen (15) days of receipt of a purchase order.", ("ce", "4"))
    b.heading("5. Quality Inspection")
    b.para(("cs", "6"), "5.1 The Materials shall be inspected as may be mutually agreed between the parties.", ("ce", "6"))
    b.heading("6. Payment Terms")
    b.para(("cs", "1"), "6.1 The Company shall pay all undisputed invoices within forty-five (45) days of receipt of a valid invoice.", ("ce", "1"))
    b.heading("7. Penalties")
    b.para(("cs", "5"), "7.1 Any amount not paid by its due date shall attract a penalty of 2% per day until payment is made.", ("ce", "5"))
    b.heading("8. Limitation of Liability")
    b.para(("cs", "2"), "8.1 The Company shall be liable to the Vendor for all losses of any kind whatsoever arising from this Agreement.", ("ce", "2"))
    b.heading("9. Governing Law and Dispute Resolution")
    b.para(("cs", "3"), "9.1 This Agreement shall be governed by the laws of Singapore and any dispute shall be referred to arbitration seated in Singapore.", ("ce", "3"))
    _sunrise_common_tail(b, True)
    b.heading("Schedule A — Materials and Prices")
    b.table([[["Material"], ["Price"]],
             [["Paracetamol API (per kg)"], ["INR 410"]],
             [["Microcrystalline cellulose (per kg)"], ["INR 165"]]])
    b.comment("1", FIN[0], FIN[1], F, "Change payment from 45 days to 30 days.")
    b.comment("2", LEG[0], LEG[1], L, "Introduce a reasonable liability cap.")
    b.comment("3", LEG[0], LEG[1], L, "Add a confidentiality clause.")
    b.comment("4", PRO[0], PRO[1], P, "Reduce the delivery lead time to 7 days.")
    b.comment("5", FIN[0], FIN[1], F, "Remove “penalty of 2% per day” from this clause.")
    b.comment("6", PRO[0], PRO[1], P, "Clarify the quality inspection responsibilities.")
    return b.build()


def sunrise_v2() -> bytes:
    """Upload test, version 2 (vendor revision with tracked changes). Expected comment check: payment, liability cap and
    confidentiality Addressed; lead time Partially Addressed (10 days, not 7); penalty Unresolved; inspection Requires Verification."""
    T = "2026-11-24T15:00:00Z"
    F, P, V = "2026-11-10T09:30:00Z", "2026-11-11T10:20:00Z", "2026-11-25T08:40:00Z"
    b = DocxBuilder(title="Raw Material Supply Agreement — v2 (Vendor revision)")
    _sunrise_common_head(b)
    b.heading("4. Delivery Responsibilities")
    b.para(("cs", "4"), "4.1 The Vendor shall deliver each order to the Company’s plant at Ahmedabad within ",
           ("del", "fifteen (15)", SUN_REV, T), ("ins", "ten (10)", SUN_REV, T), " days of receipt of a purchase order.", ("ce", "4"))
    b.heading("5. Quality Inspection")
    b.para("5.1 The Materials shall be inspected ", ("del", "as may be mutually agreed between the parties", SUN_REV, T),
           ("ins", "by the Company’s quality team within five (5) days of delivery against the agreed specifications", SUN_REV, T), ".")
    b.heading("6. Payment Terms")
    b.para(("cs", "1"), "6.1 The Company shall pay all undisputed invoices within ", ("del", "forty-five (45)", SUN_REV, T),
           ("ins", "thirty (30)", SUN_REV, T), " days of receipt of a valid invoice.", ("ce", "1"))
    b.heading("7. Penalties")
    b.para(("cs", "5"), "7.1 Any amount not paid by its due date shall attract a penalty of 2% per day until payment is made.", ("ce", "5"))
    b.heading("8. Limitation of Liability")
    b.para("8.1 ", ("del", "The Company shall be liable to the Vendor for all losses of any kind whatsoever arising from this Agreement.", SUN_REV, T),
           ("ins", "The aggregate liability of each party under this Agreement shall not exceed the total fees paid in the twelve (12) "
                   "months preceding the claim.", SUN_REV, T))
    b.heading("9. Governing Law and Dispute Resolution")
    b.para("9.1 This Agreement shall be governed by the laws of ", ("del", "Singapore", SUN_REV, T), ("ins", "India", SUN_REV, T),
           " and any dispute shall be referred to arbitration seated in ", ("del", "Singapore", SUN_REV, T), ("ins", "Mumbai", SUN_REV, T), ".")
    _sunrise_common_tail(b, False)
    b.para(("ins", "14. Confidentiality", SUN_REV, T), style="Heading1")
    b.para(("ins", "14.1 Each party shall keep confidential all information received from the other party and shall not disclose it to "
                   "any third party without prior written consent, during the term and for three (3) years thereafter.", SUN_REV, T))
    b.heading("Schedule A — Materials and Prices")
    b.table([[["Material"], ["Price"]],
             [["Paracetamol API (per kg)"], ["INR 410"]],
             [["Microcrystalline cellulose (per kg)"], ["INR 165"]]])
    # comments kept in the vendor's file: finance comment resolved in Word, lead-time comment answered, penalty comment still open
    b.comment("1", FIN[0], FIN[1], F, "Change payment from 45 days to 30 days.", done=True)
    b.comment("4", PRO[0], PRO[1], P, "Reduce the delivery lead time to 7 days.")
    b.comment("7", SUN_REV, "SL", V, "Ten days is the fastest lead time we can commit to.", parent="4")
    b.comment("5", FIN[0], FIN[1], F, "Remove “penalty of 2% per day” from this clause.")
    return b.build()


def sunrise_v3() -> bytes:
    """Upload test, version 3 (vendor's final revision). v2's changes are accepted into clean text; the new edits are tracked.
    Fixes what was still open: the 2%-per-day penalty becomes 1% per month interest, delivery drops to 7 days, automatic
    renewal becomes renewal by written agreement, and the data protection clause gains security and breach-notice duties."""
    T = "2026-12-02T11:00:00Z"
    F, P, V, V2 = "2026-11-10T09:30:00Z", "2026-11-11T10:20:00Z", "2026-11-25T08:40:00Z", "2026-12-02T11:05:00Z"
    b = DocxBuilder(title="Raw Material Supply Agreement — v3 (Vendor final revision)")
    b.title_para("RAW MATERIAL SUPPLY AGREEMENT")
    b.para(BANNER)
    b.para(f"This Raw Material Supply Agreement (the “Agreement”) is entered into on 2 November 2026 between {COMPANY}, "
           "a company incorporated under the Companies Act, 2013 (the “Company”), and "
           f"{SUNRISE}, a company incorporated under the Companies Act, 2013 (the “Vendor”).")
    b.heading("1. Definitions")
    b.para("1.1 “Materials” means the active pharmaceutical ingredients and excipients listed in Schedule A.")
    b.heading("2. Term and Renewal")
    b.para("2.1 This Agreement shall be effective from 1 December 2026 and shall remain in force for a period of three (3) years "
           "from the Effective Date. Thereafter it ",
           ("del", "shall automatically renew for successive periods of one (1) year unless either party gives written notice of non-renewal", SUN_REV, T),
           ("ins", "may be renewed for a further period only by written agreement signed by both parties at least sixty (60) days before expiry", SUN_REV, T),
           ".")
    b.heading("3. Supply of Materials")
    b.para("3.1 The Vendor shall supply the Materials in accordance with the specifications in Schedule A and each purchase order issued by the Company.")
    b.heading("4. Delivery Responsibilities")
    b.para(("cs", "4"), "4.1 The Vendor shall deliver each order to the Company’s plant at Ahmedabad within ",
           ("del", "ten (10)", SUN_REV, T), ("ins", "seven (7)", SUN_REV, T), " days of receipt of a purchase order.", ("ce", "4"))
    b.heading("5. Quality Inspection")
    b.para("5.1 The Materials shall be inspected by the Company’s quality team within five (5) days of delivery against the agreed specifications.")
    b.heading("6. Payment Terms")
    b.para("6.1 The Company shall pay all undisputed invoices within thirty (30) days of receipt of a valid invoice.")
    b.heading("7. Penalties")
    b.para(("cs", "5"), "7.1 Any amount not paid by its due date shall attract ",
           ("del", "a penalty of 2% per day until payment is made", SUN_REV, T),
           ("ins", "simple interest at one percent (1%) per month on the undisputed overdue amount until payment is made", SUN_REV, T),
           ".", ("ce", "5"))
    b.heading("8. Limitation of Liability")
    b.para("8.1 The aggregate liability of each party under this Agreement shall not exceed the total fees paid in the twelve (12) "
           "months preceding the claim.")
    b.heading("9. Governing Law and Dispute Resolution")
    b.para("9.1 This Agreement shall be governed by the laws of India and any dispute shall be referred to arbitration seated in Mumbai.")
    b.heading("10. Data Protection")
    b.para("10.1 Each party shall process any personal data received under this Agreement in compliance with the Digital Personal Data Protection Act, 2023.")
    b.para(("ins", "10.2 Each party shall keep such personal data secure using reasonable technical and organisational safeguards, use it only "
                   "for the purposes of this Agreement, notify the other party in writing within seventy-two (72) hours of becoming aware of any "
                   "personal data breach, and return or delete the personal data on expiry or termination of this Agreement.", SUN_REV, T))
    b.heading("11. Force Majeure")
    b.para("11.1 Neither party shall be liable for any delay caused by force majeure events beyond its reasonable control, provided it notifies the other party promptly.")
    b.heading("12. Termination")
    b.para("12.1 Either party may terminate this Agreement by giving sixty (60) days’ prior written notice to the other party.")
    b.heading("13. Indemnification")
    b.para("13.1 Each party shall indemnify the other party against third-party claims arising from its breach of this Agreement.")
    b.heading("14. Confidentiality")
    b.para("14.1 Each party shall keep confidential all information received from the other party and shall not disclose it to "
           "any third party without prior written consent, during the term and for three (3) years thereafter.")
    b.heading("Schedule A — Materials and Prices")
    b.table([[["Material"], ["Price"]],
             [["Paracetamol API (per kg)"], ["INR 410"]],
             [["Microcrystalline cellulose (per kg)"], ["INR 165"]]])
    # the two comments still open after v2, now marked resolved in Word with the vendor's replies
    b.comment("4", PRO[0], PRO[1], P, "Reduce the delivery lead time to 7 days.", done=True)
    b.comment("7", SUN_REV, "SL", V, "Ten days is the fastest lead time we can commit to.", parent="4", done=True)
    b.comment("8", SUN_REV, "SL", V2, "Agreed: seven days from purchase order.", parent="4", done=True)
    b.comment("5", FIN[0], FIN[1], F, "Remove “penalty of 2% per day” from this clause.", done=True)
    b.comment("9", SUN_REV, "SL", V2, "Replaced with 1% per month interest, in line with your finance policy.", parent="5", done=True)
    return b.build()


def cmo_agreement(signed_edit: bool = False) -> bytes:
    """Fictional contract manufacturing agreement for the Noklot brand at a third-party site.
    signed_edit=True gives a "signed copy" where the counterparty quietly changed the recall clause."""
    b = DocxBuilder(title="Contract Manufacturing Agreement")
    b.title_para("CONTRACT MANUFACTURING AGREEMENT")
    b.para(BANNER)
    b.para(f"This Contract Manufacturing Agreement is made on 5 January 2026 between {COMPANY} (the “Company”), and Shivalik "
           "Formulations Private Limited, Baddi (the “Manufacturer”).")
    b.heading("1. Products")
    b.para("1.1 The Manufacturer shall manufacture Noklot tablets (the “Product”) for the Company under a loan licence, strictly in "
           "accordance with the specifications approved by the Company.")
    b.heading("2. Quality and GMP")
    b.para("2.1 The Manufacturer shall comply with Good Manufacturing Practices under Schedule M of the Drugs and Cosmetics Rules, 1945 "
           "and with the Quality Agreement signed between the parties.")
    b.para("2.2 Each batch shall be released only with a certificate of analysis approved by the Company’s quality assurance team.")
    b.heading("3. Term")
    b.para("3.1 This Agreement shall be effective from 1 February 2026 and shall remain in force for a period of three (3) years.")
    b.heading("4. Pricing and Payment")
    b.para("4.1 The Company shall pay the conversion charges in Schedule 1 within forty-five (45) days of the invoice date.")
    b.heading("5. Product Recall")
    if signed_edit:
        b.para("5.1 The costs of any recall shall be shared equally between the parties, irrespective of the cause of the recall.")
    else:
        b.para("5.1 The Manufacturer shall bear all costs of any recall caused by its failure to comply with the specifications or GMP.")
    b.heading("6. Audit Rights")
    b.para("6.1 The Company and any regulator may inspect the manufacturing site and batch records on seven (7) days’ notice.")
    b.heading("7. Limitation of Liability")
    b.para("7.1 The aggregate liability of the Manufacturer shall not exceed the conversion charges paid in the twelve (12) months "
           "preceding the claim, except for recall costs and breach of GMP.")
    b.heading("8. Confidentiality")
    b.para("8.1 Each party shall keep confidential all formulations, specifications and commercial terms received from the other party.")
    b.heading("9. Termination")
    b.para("9.1 Either party may terminate this Agreement by giving ninety (90) days’ written notice.")
    b.heading("10. Governing Law and Dispute Resolution")
    b.para("10.1 This Agreement shall be governed by the laws of India. Disputes shall be resolved by arbitration seated in Ahmedabad.")
    return b.build()


def cmo_counterparty_draft() -> bytes:
    """Fictional manufacturer's first draft of a contract manufacturing agreement, written to test the clause bank check.
    Expected: quality and confidentiality use our preferred wording; batch release and recall use approved fallbacks;
    change control and audit use different wording; liability and governing law hit red lines; pharmacovigilance,
    licences and indemnity are missing."""
    from app.services.clause_bank import STARTER_CLAUSES
    bank = {c["category"]: c for c in STARTER_CLAUSES}
    b = DocxBuilder(title="Contract Manufacturing Agreement - Manufacturer draft")
    b.title_para("CONTRACT MANUFACTURING AGREEMENT")
    b.para(BANNER)
    b.para(f"Draft received from the Manufacturer on 10 November 2026. This Contract Manufacturing Agreement is made between {COMPANY} "
           "(the “Company”) and Sunvale Pharma LLP, Sikkim (the “Manufacturer”).")
    b.heading("1. Products")
    b.para("1.1 The Manufacturer shall manufacture Noklot tablets (the “Products”) for the Company under a loan licence.")
    b.heading("2. Quality and GMP")
    b.para("2.1 " + bank["quality_gmp"]["clause_text"])
    b.heading("3. Batch Release")
    b.para("3.1 " + bank["batch_release"]["fallbacks"][0]["text"])
    b.heading("4. Change Control")
    b.para("4.1 The Manufacturer shall inform the Company of any significant change in the manufacturing process within a "
           "reasonable time after making it.")
    b.heading("5. Product Recall")
    b.para("5.1 " + bank["recall"]["fallbacks"][0]["text"])
    b.heading("6. Audit Rights")
    b.para("6.1 The Company may audit the site once every two (2) years on sixty (60) days' written notice.")
    b.heading("7. Limitation of Liability")
    b.para("7.1 The aggregate liability of the Manufacturer under this Agreement, including recall costs and product liability claims, "
           "shall not exceed the charges paid in the three (3) months preceding the claim.")
    b.heading("8. Confidentiality")
    b.para("8.1 " + bank["confidentiality"]["clause_text"])
    b.heading("9. Termination")
    b.para("9.1 " + bank["termination"]["clause_text"])
    b.heading("10. Governing Law and Dispute Resolution")
    b.para("10.1 This Agreement shall be governed by the laws of England. Disputes shall be resolved by arbitration in London.")
    return b.build()


TEST_PAIR = {
    "test_upload/supply_agreement_v1_upload_first.docx": sunrise_v1,
    "test_upload/supply_agreement_v2_upload_as_revision.docx": sunrise_v2,
    "test_upload/supply_agreement_v3_final_revision.docx": sunrise_v3,
    "signed_copy_check/1_cmo_noklot_upload_first.docx": cmo_agreement,
    "signed_copy_check/2_cmo_noklot_signed_copy_matches.docx": cmo_agreement,
    "signed_copy_check/3_cmo_noklot_signed_copy_with_hidden_edit.docx": lambda: cmo_agreement(signed_edit=True),
    "clause_bank_check/cmo_draft_from_manufacturer.docx": cmo_counterparty_draft,
}


ALL_SAMPLES = {
    "01_packaging_supply_agreement_scenario1.docx": novapack,
    "02_logistics_agreement_v1_with_comments.docx": apex_v1,
    "03_logistics_agreement_v2_tracked_changes.docx": apex_v2,
    "04_logistics_agreement_v3_reopened_conflicts.docx": apex_v3,
    "05_mutual_nda.pdf": nda_pdf,
    "06_clinical_courier_scanned.pdf": scanned_pdf,
    "07_distribution_agreement.docx": distribution,
    "08_it_support_services.docx": it_services,
    "template_standard_vendor_agreement.docx": vendor_template,
}
