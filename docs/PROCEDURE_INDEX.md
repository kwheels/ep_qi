# Procedure inventory

## Categorization and access cohort

For duplicated reconstructed procedure sections with interleaved discharge headings, the extractor can recover listed procedures through the following `ANESTHESIA` heading, bounded by the next procedures header. Recovery is allowed only if all intervening headings are discharge-instruction headings; HISTORY, PROCEDURE AND DETAILS and other substantive headings still stop extraction. These records retain `interleaved_discharge_text_in_procedure_section` for QC. A recovered explicit lead insertion establishes `note_access_eligible=1`, even if the retained extraction flag keeps `needs_review=1`. `review_reasons` explains whether review is for unresolved eligibility, extraction, uncertain items or nontransvenous device mentions. Multiple access techniques and lead abandonment alone do not make an otherwise clear lead insertion ineligible.

Subcutaneous ICD detection examines the full original item, including device details after a colon: `ICD insertion: Boston Scientific Sub-Q ICD` is categorized as `subcutaneous_icd`, not a transvenous ICD. Supported variants include Sub-Q/Subcutaneous ICD, S-ICD/SQ-ICD, Extravascular ICD and EV-ICD, including common spacing/hyphen variants. Extravascular ICD is categorized separately. Neither category qualifies the case without a separate qualifying transvenous implant/lead item. Such mixed cases remain provisionally eligible and are flagged for review. A generic subcutaneous pocket is not an ICD-type match.

The inventory also scans the entire `full_note` for those device phrases, retaining flags and evidence in `procedure_records.csv` and then `procedure_eligibility.csv`. Full-note matches can refer to history or removed hardware; they do not automatically cancel a separate qualifying implant. Review flags identify those possible mixed/historical cases. Regenerate both inventory and categories to capture full-note evidence; rerunning the categorizer alone corrects items already present in the old inventory but cannot add whole-note flags.

Regenerate the inventory with the updated extractor, then categorize it:

```bash
python3 scripts/index_procedures.py \
  /home/kwheels/cied_complications/device_procedure_note_reconstruction/device_procedure_note_reconstruction/04_best_device_procedure_note_per_index_procedure.csv \
  --out-dir /home/kwheels/cied_complications/procedure_inventory_v2

python3 scripts/categorize_procedures.py \
  /home/kwheels/cied_complications/procedure_inventory_v2 \
  --out-dir /home/kwheels/cied_complications/procedure_categories_v1
```

The extractor now processes **all** matching sections, bounded by the next anesthesia heading, another recognized section heading, or the next procedures heading. Missing reliable end boundaries remain flagged and are not scanned to the end of the note. Original sections/items are retained and unique procedure counts do not inflate for duplicate sections. Alternative boundaries and duplicate sections remain in the extraction audit. These rules reduce, but do not guarantee elimination of, unrelated text in malformed notes.

Categorization produces:

- `categorized_procedure_index.csv`: labels, proposed categories, qualifying flags, unique MRN/date counts and a blank `reviewed_category` field for review. The same label can have different categories when full original device descriptions differ. Edits in `reviewed_category` are for review only; automatic application is not implemented.
- `procedure_eligibility.csv`: one row per MRN/date, aggregating all notes/items; includes `note_access_eligible`, supporting labels, all categories and review flags.
- `procedure_eligibility_review.csv`: uncertain categories and parsing issues to adjudicate.
- `excluded_missing_sections.csv`: procedures with no requested section in any source note. These are excluded from note-derived eligibility but preserved in an audit. The count is measured from the input, not hardcoded as four.
- `categorized_items.csv`: every original item with its proposed category.

Rules reflect the requested cohort:

- Permanent transvenous pacemaker/ICD insertion and transvenous lead insertion qualify.
- Attempted/unsuccessful transvenous lead implants qualify.
- ILR insertion/removal, leadless devices, temporary pacing and EP studies alone do not qualify. Their presence does not override a separate qualifying permanent implant item in the same procedure.
- Full item text is checked for leadless terminology, including Aveir/Micra, even when the shortened index label only says pacemaker insertion.
- Generator-only/change items are separately flagged with `generator_miheart_check`; final generator-change exclusion still needs the MiHeart/R step. Generator insertion alone is not evidence of new transvenous lead access.
- Lead revision/reposition without explicit insertion, subcutaneous/epicardial systems, generic device descriptions and unknown wording remain manual-review categories.

`note_access_eligible` is 1 for a documented qualifying component, 0 for missing-section exclusions or no qualifying component among otherwise recognized items, and blank when unresolved labels/parsing prevent a decision. `needs_review` can still be 1 when the flag is 1; review uncertainty before applying the cohort filter. These are **proposed note-based labels**, not a modification to the R analysis or a final clinical adjudication. No whole-database exclusions occur here.

The original roughly 200 index entries are distinct text labels/components, not 200 independent patient procedures. Different labels may refer to the same procedure type, and one procedure can contribute multiple categories.

Run from `ep_qi` after `git pull`. Requires only Python 3.6+ and the accompanying `reconcile_access.py`.

```bash
python3 index_procedures.py \
  /home/kwheels/cied_complications/device_procedure_note_reconstruction/device_procedure_note_reconstruction/04_best_device_procedure_note_per_index_procedure.csv \
  --out-dir /home/kwheels/cied_complications/procedure_inventory_v1
```

Start with **procedure_index.csv**, a frequency-sorted index of procedure labels with a blank `review_category` column for your classifications:

- `procedure_count`: distinct MRN/date procedures containing that label. A repeated note or repeated label in the same procedure counts once.
- `patient_count`: distinct normalized MRNs containing that label.
- `source_note_count`: input records containing the label.
- `item_mention_count`: listed item occurrences, including repeated items/notes.
- `invalid_key_note_count`: notes with unusable MRN/date keys, excluded from distinct procedure/patient counts.
- `loop_recorder_term`: keyword review aid for loop recorder/implantable cardiac monitor/ILR/ICM terminology. This does not exclude a procedure.

Other outputs:

- `procedure_records.csv`: one row per original source note, MRN, procedure date, note ID, list of labels, number of listed items, distinct label count, loop-recorder mention flag, original section and extraction-review flags.
- `procedure_items.csv`: one row per listed item, with complete original text and the normalized label. This preserves manufacturer/model/serial information for local review.
- `procedure_extraction_review.csv`: source notes with missing boundaries, empty sections, multiple matching sections, uncertain unbulleted splitting or invalid keys.

The extractor reads all `PROCEDURES PERFORMED:` sections using the boundaries described above. Bulleted/numbered items are separated and wrapped lines joined. Without bullets a section is retained as one provisional item and flagged; it may contain several procedures needing manual splitting. Very unusual bullet styles may also need review.

Index labels strip text after the first colon, which commonly contains device manufacturer/model/serial details, normalize whitespace and group case-insensitively. This is an explicit first-pass grouping, not a clinical taxonomy: similar labels with different wording remain separate. Check `procedure_items.csv` before combining labels or applying exclusions. The complete original item is preserved, so no model-specific distinctions are irreversibly lost.

A procedure containing a loop-recorder item and another intervention must be reviewed as a whole; the keyword flag does not mean loop-recorder-only or prove the absence of venous access. Counts refer to procedures/components documented in this partial notes collection, not the entire database. Totals across procedure labels overlap because multiple components can occur in one procedure. No cohort or R analysis is changed.

Both inventory and categorization output directories may already exist. Their named generated CSVs are replaced on rerun; unrelated files are preserved. Regeneration resets editable fields such as `review_category` and `reviewed_category`, so save adjudicated copies under a different filename before rerunning. Outputs may contain PHI and remain local; do not upload them to GitHub. Use the original notes CSV containing `full_note`, not `access_technique_reviewed.csv`.

```bash
python3 -m unittest discover -s tests -p test_index_procedures.py -v
```

A clear leadless-only implant with only adjuncts and discharge-text items is marked `excluded_leadless_only`, with `note_access_eligible=0` and `needs_review=0`. Extraction flags remain available for audit. Uncertain additional interventions, critical parsing errors, and separately documented qualifying transvenous implants retain their existing handling.

Leadless recognition includes Abbott IPG LSP model names and explicit leadless PROCEDURE headings for atrial/ventricular device-insertion items. Straightforward revision/reposition cases use revision_requires_positive_access_flag with blank note_access_eligible and needs_review=0: the abstract R merge retains them only with a positive access flag from either database or notes, otherwise excludes them. The blank preserves the opportunity to check MiHeart before exclusion.

Extravascular ICD recognition includes EV-CD (a wording variant), Medtronic Aurora, generator model DVEA3E4, and lead model EV240163. Full original procedure items retain these model clues after label shortening; EV lead insertion is not classified as transvenous lead insertion. Full-note mentions remain audit clues rather than automatic exclusions when an independent qualifying implant is documented.

Lead repair without a separately documented qualifying implant/lead insertion is classified lead_repair_only and automatically excluded (excluded_lead_repair_only). Adjuncts and discharge-text contamination alone do not require review. A separate qualifying transvenous implant still takes precedence.

Subcutaneous lead/coil/array and 6996S/6996SQ items are tunneled nontransvenous components, not transvenous lead insertions. `has_tunneled_access` also groups recognized Sub-Q/EV ICD components; `tunneled_access_only=1` automatically excludes cases without a separate qualifying component. Mixed transvenous implants remain eligible and flagged.

Procedure records and eligibility exports now include lead_count (new plus attempted permanent transvenous lead insertions), count-review fields and conflicting source values. Ambiguous counts stay blank. The separate count-only extractor avoids overwriting reviewed eligibility files; see the abstract analysis documentation.
