# HRS abstract numerical analysis

This is a standalone analysis with three procedure-level two-sided Fisher exact comparisons and **no Firth regression**. It rebuilds the cohort from the original databases, reviewed access labels and procedure eligibility. It does not source the older v2 analysis or require its regression section to run.

From the `ep_qi` root on Armis2:

```bash
cd /home/kwheels/cied_complications/code/ep_qi
cied_data=/home/kwheels/cied_complications
python3 scripts/index_procedures.py \
  "$cied_data/device_procedure_note_reconstruction/device_procedure_note_reconstruction/04_best_device_procedure_note_per_index_procedure.csv" \
  --out-dir "$cied_data/procedure_inventory_v2"
python3 scripts/categorize_procedures.py \
  "$cied_data/procedure_inventory_v2" --out-dir "$cied_data/procedure_categories_v1"
Rscript --vanilla -e 'stopifnot(getRversion() == "4.5.1")'
Rscript analysis/hrs_abstract_analysis.R
```

The Python steps regenerate note eligibility for R. Keep the manually reviewed `access_technique_reviewed.csv` and save any manual edits in the generated inventory or category CSVs before regeneration. Use your usual Armis2 R module setup before running the R commands.

In RStudio, set the repository root as the working directory and run `analysis/hrs_abstract_analysis.R` section by section. R 4.5.1 and the existing dplyr/readr/readxl/stringr/tidyr/lubridate/janitor packages are required. Existing dplyr 1.1+ is sufficient; no newer R syntax is introduced. Synthetic checks run in the Codex workspace under R 4.5.1.

## Inputs and output location

Defaults under `/home/kwheels/cied_complications`:

- `Micropuncture.xlsx` and `manual_procedure_review.xlsx`
- `access_technique_reviewed.csv`
- `procedure_categories_v1/procedure_eligibility.csv`
- `ptx_patients_clean.csv`
- `demographic_extraction_output/patients.csv` and its `long/` extracts

The reusable output folder is **`hrs_abstract_output`**. Generated outputs are replaced on rerun, except the editable `demographic_field_map.csv` and `private/diagnosis_terms_for_review.csv`, which are preserved. The refreshed diagnosis inventory is always written separately as `private/diagnosis_terms_generated.csv`. If inputs change, reconcile any edited diagnosis review file with that generated copy.

Override paths via `options()` before `source()` if needed:

```r
options(hrs.data_dir = "/home/kwheels/cied_complications")
options(hrs.output_dir = "/home/kwheels/cied_complications/hrs_abstract_output")
source("analysis/hrs_abstract_analysis.R")
```

## Eligibility and cohort unit

After updating Sub-Q/extravascular ICD recognition, regenerate `procedure_inventory_v2` and `procedure_categories_v1` before rerunning this analysis. Generic ICD-insertion labels may previously have been misclassified when the actual Sub-Q device name appeared after a colon. Updated note eligibility excludes device-only Sub-Q/EV cases and preserves separate qualifying transvenous implants in mixed cases for review. The R database-type filter also recognizes EV/extravascular ICD codes. `private/nontransvenous_icd_audit.csv` lists matched device-type flags, full-note mentions/evidence and the final inclusion decision. Old eligibility files lack these optional fields and will not gain corrected note classifications until regenerated.

The MiHeart/manual database is the baseline. Valid duplicate MRN/date records collapse to one procedure with original rows audited. The abstract cohort includes a baseline procedure only when it passes the existing eligibility rules and has a matched procedure note. The full baseline stays in the eligibility and PTX audits. The eligibility audit and cohort flow report both `access_cohort_include` and `abstract_cohort_include`, and the cohort counts report `eligible_without_note`. PTX is matched within the existing 0–14-day post-procedure window and assigned to the most recent preceding procedure **before** exclusions. Multiple diagnosis dates assigned to one procedure count as one procedure with PTX; event counts are also reported.

Reviewed note eligibility 1 qualifies a permanent implant or attempted lead implant, while 0 excludes nonqualifying procedures. Temporary pacing/ILR/leadless items do not cancel a separate qualifying transvenous implant. Database-coded loop recorder, leadless and subcutaneous ICD procedures without a qualifying note are excluded. Generator-only exclusions use the previous MiHeart rule. Extraction-coded eligible cases remain explicitly labeled in the procedure-type table.

**Revision/reposition without confirmed implant/access in the note requires a positive access-technique flag.** Default `hrs.unconfirmed_revision_policy="access_flag"` retains such a procedure only if ultrasound, micropuncture, venogram or fluoroscopy is positive in either database or available notes. FALSE/missing alone does not qualify. The audit adds `has_positive_access_flag` and a specific inclusion/exclusion reason; cohort counts report retained revisions and exclusions lacking a positive flag. This is the user's preliminary proxy for access; site and sequence remain unadjudicated. Explicit nonqualifying note eligibility and nontransvenous/generator-only exclusions are not overridden. To exclude all unresolved revisions even when a positive flag exists:

```r
options(hrs.unconfirmed_revision_policy = "exclude")
source("analysis/hrs_abstract_analysis.R")
```

Invalid-MRN database records remain in the baseline audit. Counts distinguish procedures from unique identifiable patients. Other unresolved note classifications use the previous database fallback and remain visible in the eligibility audit. Previously set R options with `hrs.unconfirmed_revision_policy="retain"` must be removed or changed to `"access_flag"`.

## Demographics and field mapping

`GenderName` and `EthnicityName` are recognized. On rerun, only previously blank automatic mappings marked `not identified`/`ambiguous` are filled when a unique candidate is newly available; existing selections are preserved. `shareable/dob_format_profile.csv` reports date-format patterns and string lengths without DOB values. Numeric text is not passed to the generic calendar-date parser. If the source is confirmed to contain Excel serial dates, set `options(hrs.dob_encoding="excel")` before sourcing the analysis (Excel 1900-date-system origin 1899-12-30); otherwise keep `"auto"`. Unparsed raw DOBs remain in `private/unparsed_dob_values.csv` for local inspection. Do not share that patient-level file.

DOB calendar text is parsed explicitly as ISO `YYYY-MM-DD` or US `MM/DD/YYYY`, accepting a trailing time of day (including minutes-only timestamps). Time is discarded for DOB. Invalid dates and two-digit birth years remain unparsed for review rather than guessing a century. The supplied DOB-format report showed slash-date strings, so keep `hrs.dob_encoding="auto"` for this dataset.

The script writes `demographic_field_map.csv` in the output root and `shareable/field_candidates.csv`. It selects a demographic field only when its candidate column is unique, preferring the patient-level file. Ambiguous/unidentified fields remain blank; the analysis runs with missing summaries rather than choosing arbitrary columns. Check this map before interpreting demographics, edit `source_file` and `column` when necessary, and rerun. Paths are relative to `demographic_extraction_output`, e.g. `patients.csv` or `long/PatientRace.csv`; column names must match the extractor output.

DOB, sex, race, ethnicity and medical history are loaded from those mapped files. Conflicting DOB/sex values for one MRN become missing and are audited. Multiple race/ethnicity responses are combined as a multi-response string; the raw category table is provisional until categories are reviewed. Patient-level demographic summaries use each identifiable patient's **first included procedure**. Procedure-level summaries are also supplied and clearly labeled. Age is attained whole years from DOB on the procedure date; ages outside 0–120 are missing and audited. PTX-only age/sex/race fields are not used to describe the whole cohort.

Female percentage uses recognized sex labels (Female/F, Male/M and listed other/nonbinary/intersex labels). Numeric or unrecognized coding stays unmapped and is counted in the missing/unmapped denominator. Review `private/race_ethnicity_sex_categories.csv` before deciding on coding changes. Missing demographics do not remove patients from the cohort. Race/ethnicity counts use all identifiable patients as the denominator, including a missing category.

## Access and tests

### Cephalic cutdown

The access parser already recognizes `cephalic vein cutdown` and `cephalic vein cut-down`. To carry adjudicated findings into R, append **`cephalic_cutdown_used`** to `access_technique_reviewed.csv`: 1 for documented use, 0 for reviewed non-use, blank for unreviewed/unknown. The column is optional for older reviewed files. Unlike the four existing reviewed technique columns, blanks in this newly added field remain unknown. Existing reviewed access labels are preserved; a new automated extract must not replace manual edits.

R retains `cephalic_cutdown_note`, `cephalic_cutdown_database` (if a database field exists), combined `cephalic_cutdown`, and corresponding source discrepancy/addition flags. Positive cutdown can provide access evidence for otherwise unresolved revisions. It does not override explicit nonqualifying note eligibility. The four existing note-only imaging/needle comparison rows stay the same; separate `shareable/cephalic_cutdown_summary.csv` reports documented use, unknown coverage and PTX counts.

Coverage reports now distinguish no imaging guidance from no recognized access route/guidance: `private/noteonly_no_guidance_listed.csv` retains all cases without ultrasound/venogram/fluoroscopy positives, including documented cutdowns; `private/noteonly_no_access_listed.csv` omits known cutdown cases from that review queue. Micropuncture-only cases still need guidance/route review. `noteonly_access_coverage.csv` separately counts cutdown cases and the union of imaging guidance or cutdown. Fluoroscopy used only to confirm wires after cutdown is not automatically needle-access fluoroscopy. Rerun the main analysis after editing the reviewed CSV; the standalone review exporter only reads the previously saved dataset.

To investigate note-covered procedures with no ultrasound/venogram/fluoroscopy listed, run `Rscript analysis/review_note_access.R` after an analysis run. This reads the saved final procedure CSV without rerunning the full analysis. It writes the private no-guidance/no-access review files described above, `shareable/noteonly_access_coverage.csv` (union/overlap/missingness counts), and `shareable/noteonly_access_patterns.csv` (observed guidance/cutdown combinations and PTX counts). These are also generated by the main script. No positive guidance means none of the three imaging flags is TRUE; all-FALSE and unknown cases are distinguished. Micropuncture alone still appears in the review because it does not identify imaging guidance or a surgical route. Ultrasound can overlap either imaging group, so summing individual technique counts is not the number of unique covered procedures. The review does not establish that venous access was absent and does not exclude additional records.

All analytical tables and figures start from the note-covered abstract cohort. Two variants are generated alongside its composite-imaging `access_chisquared.csv`:

- `access_chisquared_completedemo.csv`: included procedures with a valid MRN and a successful demographic linkage. This excludes the currently identified missing-MRN records. It does not additionally require complete race, ethnicity, age or sex fields.
- `access_chisquared_noteonly.csv`: the same abstract cohort as the primary table, with imaging split into two categories. Uses the same combined database-plus-note access flags; it does not switch to note-only exposure values. This file has four rows: micropuncture, ultrasound, venogram, and fluoroscopy without venogram. Venogram takes priority when both imaging techniques are documented, so those last two positive groups do not overlap. Each row uses its own used-vs-not-used Fisher exact comparison against PTX. The full and demographic-linked files keep the combined venogram/fluoroscopy row.

Both recalculate their Fisher exact comparisons with newly calculated denominators. PTX assignment is preserved from the full baseline and is not redone after subsetting. `access_sensitivity_cohort_counts.csv` gives procedure counts, unique identifiable patients, PTX counts/rates, note coverage and demographic linkage for full/completedemo/noteonly. The `full` and `noteonly` rows now have identical cohort counts. Missing exposure values are handled separately for each test. Empty subsets or degenerate tables produce missing P values rather than errors.

Anything-counts documentation is retained for micropuncture and ultrasound. The third exposure is **venogram OR original documented fluoroscopy** (before exclusive-category recoding). TRUE in either makes the combined flag TRUE; both FALSE make it FALSE; otherwise it is unknown. This is an OR between two different techniques: a negative venogram flag alone cannot establish absence of fluoroscopy. Each test's missing denominator is explicit. Original source flags remain available for audit.

Each technique is a separate used-vs-not-used 2x2 comparison against PTX. Techniques can overlap. All raw p-values now use `fisher.test(..., alternative="two.sided")`. Legacy `access_chisquared*.csv` filenames and the `access_chisquare()` helper name are retained for compatibility; `pearson_chisq` and `df` are now missing. Expected-count diagnostics remain descriptive. Absent exposure or outcome margins produce missing p-values. Single-technique tests are unadjusted; repeated procedures are not cluster-adjusted.

## Files for review and sharing

`shareable/` contains aggregate numerical outputs and metadata without individual values:

- `cohort_counts.csv`, `cohort_flow.csv`
- `demographics_summary.csv`
- `new_implant_revision_summary.csv`
- `access_chisquared.csv`
- **`final_dataset_schema.csv`**: every final variable name, class, missing count and distinct count; no values or examples.
- **`demographic_input_schema.csv`**: headers/storage classes and profiles of up to 1,000 rows per extracted input file. Input columns are intentionally read as character; the profile is not a full-file count.
- **`field_candidates.csv`**: source columns potentially containing required demographic fields.
- `analysis_definitions.txt` and `R_session_info.txt`

Start by sharing the three bold metadata files to refine mappings and diagnosis extraction. Individual values are deliberately omitted even for MRN, PatientID, dates and free text.

`private/` contains patient/procedure datasets, eligibility and PTX audits, missingness/metadata conflicts, and the raw category/diagnosis review tables. Keep these files in the research location. `diagnosis_terms_for_review.csv` inventories every unique pipe-separated **mapped medical-history term** among included identifiable patients, with patient/procedure counts. Other diagnosis tabs are profiled in the input schema and can be mapped in a later step. Diagnosis history does not establish device indication or that a condition existed before the procedure; ischemic/nonischemic cardiomyopathy and pacemaker-indication group definitions are deliberately deferred until terms/fields are reviewed.

Although the diagnosis inventory omits MRNs, dates and PatientIDs, descriptions are free text and could themselves contain identifiers. To prepare a reviewed term list, fill `reviewed_term` with a cleaned clinical label and `approved_for_sharing=yes` for each appropriate row. The exporter only writes those edited labels with aggregate counts (default minimum five patients) and optional proposed group, not the raw description:

```bash
Rscript analysis/export_reviewed_diagnoses.R /home/kwheels/cied_complications/hrs_abstract_output/private/diagnosis_terms_for_review.csv /home/kwheels/cied_complications/hrs_abstract_output/shareable/reviewed_diagnosis_terms.csv
```

## Synthetic validation

`tests/test_abstract_analysis.R` checks missing-aware OR, cohort policies, Fisher exact results/degenerate tables, PTX assignment without row multiplication, patient-level demographics, header mapping, history counts and reviewed diagnosis export. `tests/test_abstract_runner.py` runs the complete script on synthetic workbooks and checks cohort retention, output creation and absence of individual fixture values in shareable files. Set `RSCRIPT` to your Rscript path to run this optional integration test. These checks are not validation of real diagnosis classification or final cohort adjudication.

## Abstract figures

The main analysis and `Rscript analysis/plot_access_results.R` generate two variants for each of `access_ptx`, `access_ptx_completedemo`, and `access_ptx_noteonly`: the original stem has a full 0�100% axis with an inset; the `_detail` stem has only the detail axis. Both export PDF and 300-dpi PNG at 5 x 5 inches. All detail panels share a zero-based scale. The overall cohort title, bottom notes and former fourth-quadrant definitions are omitted; technique panel headings remain. Asterisks now indicate raw p < 0.05, not sparse expected counts. Denominators and rates remain above the bars.

The figure helper recomputes two-sided Fisher exact p-values from each row's event and procedure counts, even when redrawing legacy aggregate CSVs. Redrawing does not update the source CSVs; rerun the analysis to refresh all numerical outputs. Definitions of overlapping groups, scoped fluoroscopy assumptions and the test belong in the accompanying abstract/caption and remain available in aggregate metadata.

Set `options(hrs.make_figures=FALSE)` to skip figures. Requires ggplot2 >= 3.4.0, compatible with R 4.5.1. Style overrides remain `hrs.figure_colors` (not-used, used) and `hrs.figure_family`. The default palette is #374E55 and #DF8F44. `write_access_figure(..., axis_view="detail")` renders only the detail variant at the specified stem.

For QC among included note-covered procedures, `private/noteonly_no_access_listed.csv` has no positive ultrasound, venogram, fluoroscopy or cutdown, but may have micropuncture. The stricter `private/noteonly_no_technique_listed.csv` additionally requires no positive micropuncture flag. Both use merged database/note flags and retain unknowns for review; absence of a positive flag does not prove non-use. `private/noteonly_no_guidance_listed.csv` also includes cephalic cutdown cases. Run the main analysis, or `Rscript analysis/review_note_access.R` to refresh QC lists from saved final data without redoing the analysis.

## Export selected cases without RStudio

Run `python3 scripts/export_analysis_cases.py` from the repository root. It reads the existing final procedure dataset and writes `qc_eligibility_cases.csv` (database references 659, 1884, 747, 1146), `qc_ptx_no_access_cases.csv` (2630, 2007), and `qc_case_export_status.csv` in the existing private folder. Matching uses complete semicolon-separated database row references, not substring matches. All original columns and string identifiers are retained, with matched references added. The status file explicitly reports missing references; absence does not establish the exclusion reason. Defaults correspond to the reviewed snapshot: row references may change if source inputs change. Optional input path, `--out-dir`, `--eligibility-rows` and `--ptx-rows` allow reuse. Named exports are overwritten on rerun; input remains unchanged. These exports contain patient identifiers and stay private. Import MRNs as text in Excel to retain leading zeros.

## Scoped fluoroscopy assumptions and tunneled procedures

The first updated main-analysis run preserves MRN/date membership from the existing `private/noteonly_no_access_listed.csv` in `private/fluoroscopy_assumption_subset.csv`. That snapshot is not overwritten or expanded on later runs. An alternative saved subset path can be provided via `options(hrs.fluoroscopy_assumption_subset=...)`. Without an existing subset, no assumptions are applied on that run. Only matching included, note-covered, note-eligible cases with specific atrial/right-ventricular/left-ventricular lead insertion and all three guidance flags explicitly FALSE qualify. Positive micropuncture or cephalic cutdown prevents the assumption. Generic lead insertion alone does not qualify.

`fluoroscopy_assumed` is separate from unchanged documented/source flags. `fluoroscopy_analysis` combines documented and assumed use and feeds composite/split comparisons, figures and coverage QC. `private/fluoroscopy_assumption_audit.csv` retains every matched included candidate, including those not inferred. Cohort counts/comparison tables report the inference count. This is an analysis assumption, not recovered documentation.

The categorizer recognizes Sub-Q/subcutaneous lead, coil and array descriptions and models 6996S/6996SQ before generic lead-insertion rules. It writes `has_tunneled_access` (broad nontransvenous/tunneled-component group including Sub-Q and EV ICDs) and `tunneled_access_only`. R carries these as note flags plus `tunneled_access`, automatically excludes tunneled-only cases, and saves all flagged procedures in `private/tunneled_access_audit.csv`, retaining PTX outcomes for separate review. A separate qualifying transvenous implant is retained with the mixed-case flag. These flags classify procedural components, not PTX causation. Regenerate Python inventory/categories before R to incorporate new model recognition; source access CSV corrections remain separate.

## Access-technique combinations

Three additional shareable tables are generated by the main analysis: `access_combination_chisquared.csv`, `access_combination_chisquared_completedemo.csv`, and `access_combination_chisquared_noteonly.csv`. To generate just these tables from the existing final procedure dataset, run `Rscript analysis/analyze_access_combinations.R` from the repository root. This does not recalculate eligibility, PTX assignment, source flags, or figures. Existing aggregate combination tables are replaced. Paths use the same hrs.data_dir/hrs.output_dir options as the main analysis.

Each table includes both definitions:

- **At least these techniques:** every specified technique is positive; additional techniques are permitted. Micropuncture + ultrasound thus includes cases also receiving imaging. Every feasible pair and higher-order combination is compared against procedures where at least one specified technique is known FALSE. If no component is FALSE and at least one is unknown, the combination is unknown and excluded from that comparison.
- **Exact pattern:** only the listed techniques are positive; all other considered techniques are FALSE. These mutually exclusive patterns (including singles and None documented) require all component flags to be known. Each pattern is compared against all other complete patterns. None documented means no recorded positive flag among the considered techniques, not proven non-use.

The abstract cohort and its demographic-linked subset consider micropuncture, ultrasound, and composite venogram/fluoroscopy: four inclusive combinations and eight exact patterns. The split-imaging variant of the same abstract cohort separates venogram from fluoroscopy without venogram: five inclusive pairs, two inclusive triples, and twelve feasible exact patterns. Impossible venogram-plus-exclusive-fluoroscopy patterns are omitted. Cephalic cutdown is not added to these tests; its existing separate summary is retained. The same note requirement applies to the single-technique tables and figures.

`n_used`/`ptx_used`/`pct_ptx_used` describe the combination/pattern group; `n_not_used` and corresponding fields describe its comparator. Missing counts, sparse expected counts, and non-estimable tests remain explicit. Tests are unadjusted two-sided Fisher exact, as in the single-technique analysis. `p_value_bh` supplements the raw `p_value`, with Benjamini-Hochberg adjustment separately within each definition in each cohort table. These exploratory comparisons overlap and are not independent; sparse rare-event tests require cautious interpretation. `n_fluoroscopy_assumed_in_group` reports group members carrying the scoped assumption, without changing original documentation.

RStudio combination runner: helpers are resolved from an explicit `hrs.analysis_dir` option, the sourced script path, Rscript path, active RStudio source editor (when rstudioapi is available), or the working directory. To source from elsewhere, use `source("/absolute/path/to/ep_qi/analysis/analyze_access_combinations.R")`. For pasted/line-by-line code with no saved editor path, set `options(hrs.analysis_dir="/absolute/path/to/ep_qi/analysis")`. This does not change the data directory or cohort filtering.

## Obesity and lead count

The main script now reads Comorbidities.csv (default search order: demographic_extraction_output/long, demographic_extraction_output, then data_dir). Override with `options(hrs.comorbidities_file="/path/to/Comorbidities.csv")`. Rows are collapsed by normalized MRN: any encounter Obesity=1 is positive; usable zeros with no positive/invalid row are negative. Missing rows/all missing values are unknown, not zero; invalid codes are audited. This is an ever-recorded diagnosis across the supplied extract, not an encounter-matched or proven pre-procedure diagnosis. PatientID/EncounterID are not used to infer procedure linkage.

Obesity prevalence counts unique identifiable included patients, with explicit known/unknown counts and percentages among known patients and all identifiable patients. PTX comparisons are at procedure level. Repeated procedures are not cluster-adjusted. No BMI-based obesity inference is made.

`lead_count` counts new permanent transvenous lead insertion items, including attempted/unsuccessful insertion as requested. Existing, removed, abandoned, repair-only, reposition-only, temporary, leadless, epicardial and subcutaneous/EV leads are excluded. The example with atrial, RV and LV lead insertion yields 3. This is not total leads present after the procedure and not a count of successful implants only. Attempted items have a separate flag/count. Repeated sections are deduplicated by serial identity or identical normalized items. Conflicting candidate reports, plural/ambiguous descriptions and implants with no countable lead items remain blank for review; counts are not inferred from chamber count, CRT or device model. Distinct attempted/successful descriptions that could represent the same lead require review.

The access parser and inventory expose lead_count. To refresh counts without replacing manually reviewed access/eligibility files, run:

```bash
python3 scripts/extract_lead_counts.py /home/kwheels/cied_complications/device_procedure_note_reconstruction/device_procedure_note_reconstruction/04_best_device_procedure_note_per_index_procedure.csv
Rscript analysis/analyze_obesity_leads.R
```

The extractor writes procedure_inventory_v1/lead_counts.csv, lead_count_review.csv and lead_count_rejected.csv, replacing only those files. It counts per MRN/date and never sums duplicate candidate notes. The R runner uses the saved final procedure dataset, retains note-covered included procedures, and refreshes the new predictor tables. It leaves the original saved final dataset and access figures unchanged, writing private/predictor_procedure_dataset.csv as an enriched copy. Future full analysis runs integrate the predictors into final_procedure_dataset.csv automatically. `hrs.lead_count_file` overrides the separate count path; absent separate counts fall back to eligibility lead counts or unknown.

Shareable outputs: obesity_prevalence.csv, obesity_ptx_summary.csv, lead_count_summary.csv, obesity_lead_count_ptx_tests.csv and obesity_definition.csv. The test table reports unadjusted Pearson chi-squared (no continuity correction) and Fisher two-sided exact p-values, known/missing denominators and sparse-count status. Lead count is an omnibus categorical count-by-PTX comparison (Rx2 Fisher test when more than two counts occur), not a linear trend test or adjusted model. Empty/constant groups yield explicit non-estimable results. An exact-test resource failure is reported; it never silently switches to simulation.

Private outputs: obesity_patient_audit.csv, obesity_source_qc.csv, lead_count_missing_review.csv and the enriched procedure file. Values with no usable source stay unknown. Save individual files only in the protected research location; Git contains code and synthetic checks only.

For manual lead adjudication, edit the complete lead_counts.csv and set lead_count_needs_review=0 for resolved counts; editing lead_count_review.csv alone does not change analysis inputs. Preserve an adjudicated copy before rerunning the extractor, which replaces its named outputs.

The main abstract script now has an explicit obesity/lead-count section and a commented optional adjusted-model call. Documented obesity (not continuous BMI) is the covariate. `hrs.write_qc` defaults TRUE for the local study workflow; the minimal handoff sets FALSE. `hrs.demographic_map_file` and `hrs.use_reviewed_map=TRUE` allow a packaged reviewed mapping to be read unchanged, without discovery or rewriting. Optional Firth models are disabled by default; enabling them requires logistf, complete covariate data, and scientific review of small-event/repeated-procedure limitations.
