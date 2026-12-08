# Upload test: Raw Material Supply Agreement (v1 → v2 → v3)

Two fictional Word files for testing upload, risk detection, tracked changes, version comparison, the comment check and approval blocking. The vendor ("Sunrise Fine Chemicals") is made up.

| File | What it is |
|---|---|
| `supply_agreement_v1_upload_first.docx` | The company's draft, with 6 reviewer comments from Finance, Legal and Procurement |
| `supply_agreement_v2_upload_as_revision.docx` | The vendor's reply, with tracked changes. It fixes some comments, partly fixes one and ignores one |
| `supply_agreement_v3_final_revision.docx` | The vendor's final version. It fixes everything still open, so the contract can be approved |

The expected results below come from an actual run, and are checked automatically by `backend/tests/test_sample_upload_pair.py`.

## Before you start

Start the app (backend and frontend) and open http://localhost:5173. Restart the backend if it was already running, so it picks up the latest code.

## Step 1: upload version 1

1. Sign in as **Arjun Mehta (Legal Reviewer)**. The password is `Lexora@Demo2026`.
2. Click **Upload** in the sidebar.
3. Keep **New agreement** selected and drop in `supply_agreement_v1_upload_first.docx`.
4. Fill in:
   - **Agreement title:** Raw Material Supply Agreement
   - **Agreement type:** **Vendor Agreement**. This matters: the payment and data rules apply to this type.
   - **Department:** Procurement
   - **Counterparty:** Sunrise Fine Chemicals
   - **Reviewer:** Arjun Mehta
5. Click **Upload and analyse**. Watch the progress bar, then click **Open**.

**Expected for version 1:**

| Where | What you should see |
|---|---|
| Header | Risk **97.4, High**; status **Assigned for legal review** |
| Risks tab | 7 risks. **High:** excessive penalty, missing confidentiality, unlimited liability. **Medium:** automatic renewal, liability clause without a cap, payment period differs from 30 days, unfavourable jurisdiction (Singapore) |
| Summary tab → Key details | Parties: Corona Remedies Limited; Sunrise Fine Chemicals Private Limited. Effective date 2026-12-01. Expiry 2029-11-30 (marked as worked out, needs checking). Notice period 60 days |
| Summary tab → Key details & missing clauses | Confidentiality **Missing**; Liability limitation **Incomplete** (no cap wording) |
| Comments → All comments | 6 comments: Priya Sharma (Finance) ×2, Arjun Mehta (Legal) ×2, Rahul Verma (Procurement) ×2 |
| Document → Read the document | Commented text highlighted in yellow |

## Step 2: upload version 2 (the vendor's revision)

1. In the open contract, click **More → Upload revised version**.
2. Drop in `supply_agreement_v2_upload_as_revision.docx`. You can add a change note, such as "Vendor revision".
3. Click **Upload and analyse**, then open the contract again. The version selector now shows **v2 (current)**. 

**Expected for version 2:**

| Where | What you should see |
|---|---|
| Header | Risk **26, Medium** (still Medium because one High risk remains open); status **Re-analysis** |
| Risks tab | Only 2 risks left: **Excessive penalty (High)** and **Automatic renewal (Medium)** |
| Document → Read the document | Green insertions and red deletions from *Sunrise Legal* |
| Changes → Tracked changes | 14 tracked changes (insertions and deletions), all by *Sunrise Legal* |
| Comments → All comments | The vendor's reply on the lead-time comment: "Ten days is the fastest lead time we can commit to." |

## Step 3: did the vendor do what we asked? (the main test)

Open the **Comments** tab → **Were comments addressed?** (or go to **Review tools → Comment check**, choose this contract, and check against v2).

| Reviewer comment | Expected result | Why | Word status |
|---|---|---|---|
| Change payment from 45 days to 30 days. (Priya) | **Addressed** | Clause now says 30 days | resolved |
| Introduce a reasonable liability cap. (Arjun) | **Addressed** | "shall not exceed the total fees paid in the twelve (12) months…" added | comment removed |
| Add a confidentiality clause. (Arjun) | **Addressed** | New clause 14 Confidentiality | comment removed |
| Reduce the delivery lead time to 7 days. (Rahul) | **Partially addressed** | Changed to 10 days, not 7 | open |
| Remove "penalty of 2% per day" from this clause. (Priya) | **Unresolved** | Penalty wording unchanged | open |
| Clarify the quality inspection responsibilities. (Rahul) | **Requires verification** | Clause was reworded; a person must judge | comment removed |

Then click **Verify / override** on the inspection comment. You should be asked for a reason, and the change should appear in **History**.

## Step 4: compare v1 and v2

Go to **Review tools → Compare versions**, choose this contract, and pick v1 → v2.

- **Summary:** 5 modified clauses, 1 added (Confidentiality).
- **Resolved risks (5):** unlimited liability, liability without a cap, non-standard payment, missing confidentiality, unfavourable jurisdiction. **New risks:** none.
- **Switch to "Semantic"** and check the explanations:
  - Payment Terms: *Payment period changes from 45 to 30 days.*
  - Limitation of Liability: *Unlimited liability language is removed. A liability cap is introduced.*
  - Governing Law: *Jurisdiction changes (singapore → mumbai, india).*
  - Confidentiality: *New confidentiality clause introduced.*
- **Export:** the PDF and Excel buttons should download a report.

## Step 5: approval is blocked

1. On the contract, click **Review revision** (or **Start review**), then **Request approval**.
2. **Expected:** a warning listing **4 blockers**:
   - the open High risk *Excessive penalty*;
   - 3 comments not addressed: lead time, penalty and inspection.
3. You can choose to proceed with warnings. If you then sign in as **Sanjay Iyer (Management Approver)** and try **Approve**, it is refused until the blockers are cleared, or a Legal Admin overrides them.

## Step 5b: upload version 3 (the vendor's final revision)

What the vendor changed in v3 (shown as tracked changes by *Sunrise Legal*):

- **Penalty:** "a penalty of 2% per day" becomes "simple interest at 1% per month on the undisputed overdue amount".
- **Delivery:** 10 days becomes **7 days**, as Procurement asked.
- **Renewal:** automatic renewal is removed. The contract now renews only by written agreement.
- **Data protection:** new clause 10.2 on security, a 72-hour breach notice, and returning or deleting data.
- **Word comments:** the lead-time and penalty comments are marked resolved, with the vendor's replies.

1. Sign in as **Arjun Mehta**, open the contract, and click **More → Upload revised version**.
2. Drop in `supply_agreement_v3_final_revision.docx`, with the change note "Vendor final revision", and click **Upload and analyse**.

**Expected for version 3:**

| Where | What you should see |
|---|---|
| Header | **v3 (current)**; risk **0, Low** |
| Risks tab | No risks left |
| Changes → Tracked changes | 7 changes, all by *Sunrise Legal* |
| Comments → Were comments addressed? | Lead time and penalty now **Addressed**. Inspection is still **Requires verification** |
| Compare versions, v2 → v3 | 4 changed clauses. **Resolved risks:** Excessive penalty, Automatic renewal. **New risks:** none |

**Then finish the approval:**

1. Click **Review revision**, then **Request approval**. One blocker is left: the inspection comment, because a person has not checked it yet.
2. Cancel, open **Comments → Were comments addressed?**, and click **Verify / override** on the inspection row. Choose **Addressed** and give a reason, for example "Clause 5.1 names the quality team and a 5-day window".
3. Click **Request approval** again. It now goes through with no warnings, and the status is **Awaiting approval**.
4. Sign in as **Sanjay Iyer (Management Approver)**, open the contract, and click **Approve**. The status becomes **Approved**.

## Step 6: other quick checks

- **AI Assistant:** select this contract and ask *"Which reviewer comments are pending?"* You should get the lead-time, penalty and inspection comments.
- **Reports:** Reports → Consolidated report for this contract, as PDF and Excel.
- **Calendar:** an expiry entry for 30 Nov 2029, with a dashed border because the date is not verified yet.

## Note on AI mode

The results above are from the built-in rules, which give the same answer every time.

If watsonx.ai is switched on in `.env`, some results differ:

- The AI looks for risks the rules don't cover, and adds them to the list. The risk score, the risk count and the number of approval blockers can therefore be higher than shown here.
- The AI may mark the inspection comment **Addressed** instead of **Requires verification**. If so, verify it anyway in Step 5b to record a person's check.
- The summary text and the key-detail wording may differ.

The other comment results, the tracked changes and the comparison facts stay the same.
