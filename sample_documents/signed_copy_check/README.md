# Try the signed copy check

Three versions of one fictional contract manufacturing agreement for the Noklot brand.

1. **Upload** `1_cmo_noklot_upload_first.docx` as a new agreement. Leave the type on "Detect automatically".
   The system tags it as *Contract Manufacturing Agreement*, family *Manufacturing & quality*, brand *Noklot*,
   therapy area *Cardio-diabetes* and role *Contract manufacturer*. See the **Details** tab.
2. Open the agreement and choose **More → Upload signed copy**. Upload `2_cmo_noklot_signed_copy_matches.docx`.
   Under **Changes → Signed copy check**, the system reports that it matches.
3. Upload `3_cmo_noklot_signed_copy_with_hidden_edit.docx` the same way. The system flags clause 5.1 (product recall).
   The counterparty changed "Manufacturer bears all recall costs" to "costs shared equally".

Uploading a signed copy does not send the contract back into review, and the owner and reviewer get a notification
with the result.
