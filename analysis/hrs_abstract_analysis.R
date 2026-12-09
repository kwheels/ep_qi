# HRS abstract numerical outputs. Target: R 4.5.1, dplyr >= 1.1.
# Run from ep_qi: Rscript analysis/hrs_abstract_analysis.R
# In RStudio: setwd(repository root), then source/run this file section by section.
suppressPackageStartupMessages({
  library(dplyr); library(tidyr); library(stringr); library(lubridate)
  library(readr); library(readxl); library(janitor)
})
script_arg <- grep("^--file=", commandArgs(FALSE), value = TRUE)
analysis_dir <- getOption("hrs.analysis_dir", if (length(script_arg)) dirname(normalizePath(sub("^--file=", "", script_arg[1]))) else
  if (file.exists("analysis/note_merge_helpers.R")) "analysis" else ".")
source(file.path(analysis_dir, "note_merge_helpers.R"))
source(file.path(analysis_dir, "abstract_helpers.R"))
source(file.path(analysis_dir, "access_figures.R"))
source(file.path(analysis_dir, "predictor_helpers.R"))

# Configuration: paths can be changed here or set via options() before source().
data_dir <- getOption("hrs.data_dir", "/home/kwheels/cied_complications")
output_dir <- getOption("hrs.output_dir", file.path(data_dir, "hrs_abstract_output"))
demographic_dir <- getOption("hrs.demographic_dir", file.path(data_dir, "demographic_extraction_output"))
comorbidity_candidates <- c(file.path(demographic_dir, "long/Comorbidities.csv"),
  file.path(demographic_dir, "Comorbidities.csv"), file.path(data_dir, "Comorbidities.csv"))
comorbidity_file <- getOption("hrs.comorbidities_file", if (any(file.exists(comorbidity_candidates)))
  comorbidity_candidates[file.exists(comorbidity_candidates)][1] else comorbidity_candidates[1])
lead_count_file <- getOption("hrs.lead_count_file", file.path(data_dir, "procedure_inventory_v1/lead_counts.csv"))
eligibility_file <- getOption("hrs.eligibility_file", file.path(data_dir, "procedure_categories_v1/procedure_eligibility.csv"))
revision_policy <- getOption("hrs.unconfirmed_revision_policy", "access_flag") # "exclude" supported
dob_encoding <- getOption("hrs.dob_encoding", "auto") # set "excel" only after confirming Excel serial DOBs
write_qc <- getOption("hrs.write_qc", TRUE) # FALSE for the minimal collaborator handoff
private_dir <- file.path(output_dir, "private")
shareable_dir <- file.path(output_dir, "shareable")
if (write_qc) dir.create(private_dir, recursive = TRUE, showWarnings = FALSE)
dir.create(shareable_dir, recursive = TRUE, showWarnings = FALSE)

# 1. Merge the full baseline for PTX assignment and cohort flow.
read_procedures <- function(filename, source) {
  read_excel(file.path(data_dir, filename)) %>% clean_names() %>% mutate(
    mrn = as.character(mrn), patient_key = as.character(patient_key),
    pouch = as.character(pouch), procedure_source = source)
}
main_database <- read_procedures("Micropuncture.xlsx", "MiHeart database")
manual_database <- read_procedures("manual_procedure_review.xlsx", "Manual chart review")
reviewed_notes <- read_reviewed_notes(data_dir, eligibility_file)
merged <- merge_note_documentation(bind_rows(main_database, manual_database), reviewed_notes)
baseline <- merged$data

# 2. Assign PTX on the full baseline before eligibility exclusions. Collapse
# multiple diagnoses assigned to one procedure, avoiding row multiplication.
ptx_review <- read_csv(file.path(data_dir, "ptx_patients_clean.csv"),
                       col_types = cols(.default = "c"), show_col_types = FALSE) %>% clean_names()
ptx <- attach_ptx(baseline, ptx_review)
eligibility_audit <- abstract_cohort(ptx$data, revision_policy) %>% mutate(
  abstract_cohort_include = access_cohort_include & has_procedure_note %in% TRUE)
cohort <- eligibility_audit %>% filter(abstract_cohort_include) %>% mutate(
  micropuncture = as_access_flag(micro_puncture), ultrasound = as_access_flag(us),
  # Use original documented fluoroscopy before prior venogram-priority recoding.
  venogram_or_fluoroscopy = three_way_or(venogram, fluoroscopy_documented))
if (!nrow(cohort)) stop("No eligible procedures with matched procedure notes. Inspect eligibility inputs.")
# Freeze the existing QC subset before regenerated QC exports replace it.
assumption_file <- getOption("hrs.fluoroscopy_assumption_subset", file.path(private_dir, "fluoroscopy_assumption_subset.csv"))
if (!file.exists(assumption_file)) {
  previous_qc <- file.path(private_dir, "noteonly_no_access_listed.csv")
  if (file.exists(previous_qc)) {
    snapshot <- read_csv(previous_qc, col_types = cols(.default = "c"), show_col_types = FALSE)
    if (!all(c("mrn", "procedure_date") %in% names(snapshot))) stop("QC subset requires MRN and procedure_date.")
    write_csv(snapshot %>% select(mrn, procedure_date) %>% distinct(), assumption_file)
  }
}
assumption_subset <- if (file.exists(assumption_file))
  read_csv(assumption_file, col_types = cols(.default = "c"), show_col_types = FALSE) else
  tibble(mrn = character(), procedure_date = character())
if (!file.exists(assumption_file)) message("No saved no-access subset: no fluoroscopy assumptions applied on this run.")
cohort <- apply_scoped_fluoroscopy_assumption(cohort, assumption_subset)
# 3. Add patient demographics, ever-recorded obesity, and inserted/attempted
# lead_count. Patient prevalence and procedure-level PTX comparisons are distinct.
# A supplied reviewed map is read unchanged. Only the local study workflow
# discovers/refreshes mappings; the handoff uses its packaged reviewed map.
map_file <- getOption("hrs.demographic_map_file", file.path(output_dir, "demographic_field_map.csv"))
if (getOption("hrs.use_reviewed_map", FALSE)) {
  if (!file.exists(map_file)) stop("Reviewed demographic field map is missing: ", map_file)
  field_map <- read_csv(map_file, col_types = cols(.default = "c"), show_col_types = FALSE)
} else {
  candidates <- field_candidates(demographic_dir)
    if (!file.exists(map_file)) write_csv(suggest_field_map(candidates), map_file)
  field_map <- refresh_field_map(read_csv(map_file, col_types = cols(.default = "c"), show_col_types = FALSE), suggest_field_map(candidates))
  write_csv(field_map, map_file)
}

demo <- load_demographic_fields(demographic_dir, field_map, dob_encoding)
if (nrow(demo$dob_qc)) warning("Some DOB values could not be parsed; those ages remain unknown. Local QC can be enabled with options(hrs.write_qc=TRUE).")
cohort <- add_demographics(cohort, demo$data)
obesity <- load_obesity(comorbidity_file)
write_csv(obesity$status, file.path(shareable_dir, "obesity_definition.csv"))
if (!file.exists(comorbidity_file)) message("Comorbidities.csv unavailable: obesity remains unknown; set options(hrs.comorbidities_file=...).")
cohort <- add_predictors(cohort, obesity, lead_count_file)
write_predictor_outputs(cohort, private_dir, shareable_dir, write_qc = write_qc)

# One demographic observation per identifiable patient, age at first included
# procedure. Procedure-level demographics are also supplied explicitly.
patients <- cohort %>% filter(!is.na(mrn)) %>% arrange(mrn, procedure_date) %>% group_by(mrn) %>% slice_head(n = 1) %>% ungroup()
flow <- eligibility_audit %>% count(access_eligibility_basis, access_cohort_include, abstract_cohort_include, name = "n_procedures")
counts <- tibble(
  baseline_source_rows = nrow(main_database) + nrow(manual_database),
  baseline_procedure_records = nrow(baseline), included_procedures = nrow(cohort),
  included_patients_with_valid_mrn = nrow(patients),
  included_procedures_missing_patient_identifier = sum(is.na(cohort$mrn)),
  identifiable_patients_with_multiple_included_procedures = sum((cohort %>% filter(!is.na(mrn)) %>% count(mrn))$n > 1),
  included_with_note = sum(cohort$has_procedure_note), included_without_note = sum(!cohort$has_procedure_note),
  eligible_without_note = sum(eligibility_audit$access_cohort_include & !eligibility_audit$abstract_cohort_include),
  included_with_demographics = sum(cohort$demographics_matched),
  included_unconfirmed_revision_access = sum(cohort$unconfirmed_revision_access),
  included_revisions_by_access_flag = sum(cohort$access_eligibility_basis == "included_revision_positive_access_flag"),
  excluded_revisions_without_access_flag = sum(eligibility_audit$access_eligibility_basis == "excluded_revision_no_positive_access_flag"),
  included_procedures_with_ptx = sum(cohort$pneumothorax),
  n_fluoroscopy_assumed = sum(cohort$fluoroscopy_assumed),
  included_ptx_events = sum(cohort$ptx_event_count),
  pct_procedures_with_ptx = 100 * mean(cohort$pneumothorax),
  excluded_procedures_with_ptx = sum(eligibility_audit$pneumothorax[!eligibility_audit$abstract_cohort_include]),
  unmatched_ptx_events = nrow(ptx$unmatched), revision_policy = revision_policy)
write_csv(counts, file.path(shareable_dir, "cohort_counts.csv"))
write_csv(flow, file.path(shareable_dir, "cohort_flow.csv"))
write_csv(bind_rows(demographic_summary(patients, "Unique identifiable patients; first included procedure"),
                    demographic_summary(cohort, "Included procedures")), file.path(shareable_dir, "demographics_summary.csv"))

procedure_types <- cohort %>% group_by(procedure_group) %>% summarise(n_procedures = n(),
  n_identifiable_patients = n_distinct(mrn, na.rm = TRUE), n_ptx = sum(pneumothorax), .groups = "drop") %>%
  mutate(pct_procedures = 100 * n_procedures / nrow(cohort))
write_csv(procedure_types, file.path(shareable_dir, "new_implant_revision_summary.csv"))

# 4. Three requested procedure-level 2x2 two-sided Fisher exact comparisons.
# Groups compare used vs not-used for each technique; techniques may overlap.
# Fisher exact is used for every estimable comparison; no regression model.
access_results <- access_comparison_table(cohort)
write_csv(access_results, file.path(shareable_dir, "access_chisquared.csv"))

# Sensitivity restrictions are applied after the original PTX assignment and
# eligibility filtering. Recalculate every denominator and test in each subset.
sensitivity_cohorts <- access_sensitivity_cohorts(cohort)
write_csv(access_combination_table(cohort), file.path(shareable_dir, "access_combination_chisquared.csv"))
write_csv(access_combination_table(sensitivity_cohorts$completedemo),
          file.path(shareable_dir, "access_combination_chisquared_completedemo.csv"))
write_csv(access_combination_table(sensitivity_cohorts$noteonly, split_imaging = TRUE),
          file.path(shareable_dir, "access_combination_chisquared_noteonly.csv"))
write_csv(access_comparison_table(sensitivity_cohorts$completedemo),
          file.path(shareable_dir, "access_chisquared_completedemo.csv"))
write_csv(access_comparison_table(sensitivity_cohorts$noteonly, split_imaging = TRUE),
          file.path(shareable_dir, "access_chisquared_noteonly.csv"))
write_csv(sensitivity_cohort_counts(sensitivity_cohorts),
          file.path(shareable_dir, "access_sensitivity_cohort_counts.csv"))
if (getOption("hrs.make_figures", TRUE)) {
  write_access_figure(access_results, file.path(shareable_dir, "access_ptx"), "Eligible procedures with procedure notes")
  write_access_figure(access_comparison_table(sensitivity_cohorts$completedemo),
    file.path(shareable_dir, "access_ptx_completedemo"), "Eligible procedures with notes and demographic linkage")
  write_access_figure(access_comparison_table(sensitivity_cohorts$noteonly, split_imaging = TRUE),
    file.path(shareable_dir, "access_ptx_noteonly"), "Eligible procedures with procedure notes")
}
cephalic_summary <- sensitivity_cohorts$noteonly %>% summarise(
  n_note_procedures = n(), n_cutdown_known = sum(!is.na(cephalic_cutdown)),
  n_cutdown_used = sum(cephalic_cutdown %in% TRUE),
  n_cutdown_unknown = sum(is.na(cephalic_cutdown)),
  n_ptx_with_cutdown = sum(cephalic_cutdown %in% TRUE & pneumothorax == 1))
write_csv(cephalic_summary, file.path(shareable_dir, "cephalic_cutdown_summary.csv"))

# 5. Optional regression: NOT run or included in current abstract outputs.
# Uses documented OBESITY (0/1), not continuous BMI. Each access exposure is
# modeled separately, adjusting for obesity and new/attempted lead_count.
# Complete-case models use Firth logistic regression; see predictor_helpers.R.
# To explore later, install logistf and uncomment these two lines:
# adjusted_results <- adjusted_access_models(cohort)
# write_csv(adjusted_results, file.path(shareable_dir, "access_obesity_lead_adjusted.csv"))

# Local study audits are optional and kept out of the collaborator handoff.
if (write_qc) write_analysis_qc(cohort, patients, merged, ptx, eligibility_audit,
  demo, obesity, demographic_dir, private_dir, shareable_dir)

writeLines(capture.output(sessionInfo()), file.path(shareable_dir, "R_session_info.txt"))
writeLines(c(
  "R target: 4.5.1. Obesity and inserted/attempted lead count are analyzed. The commented adjusted-regression section is disabled by default.",
  paste("Unconfirmed revision policy:", revision_policy),
  "Patient demographics use first included procedure; procedure demographics count each procedure.",
  "The abstract cohort requires an eligible procedure and matched procedure-note data. Demographic linkage is a sensitivity restriction.",
  "Unknown access is not automatically FALSE; venogram/fluoroscopy is a three-valued OR.",
  "Scoped fluoroscopy assumptions use only the preserved no-access QC subset, specific atrial/RV/LV lead insertion and no positive technique; original documented flags are preserved.",
  "Tunneled-only subcutaneous/EV procedures are excluded; mixed qualifying transvenous implants remain separately flagged. Local QC can export their audit.",
  "Access comparisons use unadjusted two-sided Fisher exact tests. Obesity and lead-count tables also report Pearson chi-squared tests.",
  "Repeated procedures within patients are not cluster-adjusted by the requested Fisher exact tests.",
  "Field maps require verification; race/ethnicity and diagnoses remain provisional until reviewed.",
  "Aggregate results omit individual records. Input datasets contain patient-level information and require appropriate handling."
), file.path(shareable_dir, "analysis_definitions.txt"))
print(counts, width = Inf)
print(access_results, width = Inf)
print(sensitivity_cohort_counts(sensitivity_cohorts), width = Inf)
message("Abstract tables and figures saved under ", shareable_dir, ". QC exports: ", write_qc)
