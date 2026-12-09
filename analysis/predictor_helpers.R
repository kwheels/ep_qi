# Obesity and newly inserted/attempted lead predictors. R 4.5.1-compatible.
load_obesity <- function(path) {
  empty <- tibble(mrn = character(), obesity = logical(), comorbidity_rows = integer(), obesity_positive_rows = integer())
  if (!file.exists(path)) return(list(data = empty, qc = tibble(issue = "Comorbidities file unavailable"),
    status = tibble(source_available = FALSE, source_file = path, definition = "Any encounter Obesity=1; no usable value remains unknown")))
  raw <- readr::read_csv(path, col_types = readr::cols(.default = "c"), show_col_types = FALSE)
  leaf <- tolower(gsub("[^a-zA-Z0-9]", "", sub(".*__", "", names(raw))))
  find <- function(name) {
    hits <- names(raw)[leaf == name]
    if (length(hits) != 1L) stop("Expected exactly one ", name, " column in Comorbidities.csv.")
    hits
  }
  rows <- tibble(source_row = seq_len(nrow(raw)) + 1L, mrn = normalize_mrn(raw[[find("mrn")]]),
                 obesity_original = raw[[find("obesity")]])
  value <- suppressWarnings(as.numeric(rows$obesity_original))
  blank <- is.na(rows$obesity_original) | trimws(rows$obesity_original) %in% c("", "NA", "NULL")
  rows$invalid <- !blank & (is.na(value) | !(value %in% c(0, 1)))
  rows$value <- ifelse(blank | rows$invalid, NA_real_, value)
  qc <- rows %>% filter(is.na(mrn) | invalid) %>% mutate(
    issue = if_else(is.na(mrn), "Missing/invalid MRN", "Obesity value is not 0/1"))
  patients <- rows %>% filter(!is.na(mrn)) %>% group_by(mrn) %>% summarise(
    obesity = if (any(value == 1, na.rm = TRUE)) TRUE else
      if (any(invalid) || all(is.na(value))) NA else FALSE,
    comorbidity_rows = n(), obesity_positive_rows = sum(value == 1, na.rm = TRUE), .groups = "drop")
  list(data = patients, qc = qc, status = tibble(source_available = TRUE, source_file = path,
    definition = "Any encounter Obesity=1; only usable zeros=negative; no usable value remains unknown"))
}

add_predictors <- function(cohort, obesity, lead_file) {
  cohort <- cohort %>% select(-any_of(c("obesity", "comorbidity_rows", "obesity_positive_rows"))) %>%
    left_join(obesity$data, by = "mrn", na_matches = "never")
  if (!"lead_count" %in% names(cohort)) cohort$lead_count <- NA_real_
  if (file.exists(lead_file)) {
    raw <- readr::read_csv(lead_file, col_types = readr::cols(.default = "c"), show_col_types = FALSE)
    if (!all(c("mrn", "procedure_date", "lead_count") %in% names(raw))) stop("Lead-count CSV requires mrn, procedure_date and lead_count.")
    raw <- raw %>% mutate(mrn = normalize_mrn(mrn), procedure_date = parse_procedure_date(procedure_date))
    if (anyNA(raw$mrn) || anyNA(raw$procedure_date) || anyDuplicated(raw[c("mrn", "procedure_date")]))
      stop("Lead-count CSV must have valid unique MRN/date keys.")
    count <- suppressWarnings(as.numeric(raw$lead_count))
    if (any(!is.na(raw$lead_count) & trimws(raw$lead_count) != "" & is.na(count))) stop("Invalid lead_count value.")
    if (any(!is.na(count) & (count < 0 | count != floor(count)))) stop("Lead counts must be nonnegative integers.")
    if ("lead_count_needs_review" %in% names(raw)) count[as_access_flag(raw$lead_count_needs_review) %in% TRUE] <- NA_real_
    raw$lead_count_file <- count
    raw$lead_attempted_items_file <- if ("attempted_lead_insertion_items" %in% names(raw))
      suppressWarnings(as.numeric(raw$attempted_lead_insertion_items)) else NA_real_
    raw$lead_file_matched <- TRUE
    cohort <- left_join(cohort, raw %>% select(mrn, procedure_date, lead_count_file, lead_file_matched, lead_attempted_items_file),
                        by = c("mrn", "procedure_date"), na_matches = "never")
    cohort$lead_count <- ifelse(cohort$lead_file_matched %in% TRUE, cohort$lead_count_file, cohort$lead_count)
    cohort$lead_attempted_items <- cohort$lead_attempted_items_file
    cohort <- cohort %>% select(-lead_count_file, -lead_file_matched, -lead_attempted_items_file)
  }
  cohort$lead_count <- as.numeric(cohort$lead_count)
  cohort
}

predictor_ptx_test <- function(data, variable, label, binary = FALSE) {
  value <- data[[variable]]
  outcome <- as_access_flag(data$pneumothorax)
  known <- !is.na(value) & !is.na(outcome)
  levels <- if (binary) c(FALSE, TRUE) else sort(unique(value[known]))
  tab <- table(factor(value[known], levels = levels), factor(outcome[known], levels = c(FALSE, TRUE)))
  estimable <- nrow(tab) >= 2L && all(rowSums(tab) > 0) && all(colSums(tab) > 0)
  chi <- fisher <- expected <- NA_real_
  status <- "Not estimable: absent predictor/outcome group"
  if (estimable) {
    test <- suppressWarnings(stats::chisq.test(tab, correct = FALSE))
    chi <- unname(test$p.value)
    expected <- min(test$expected)
    exact <- tryCatch(stats::fisher.test(tab, alternative = "two.sided", workspace = 2000000L), error = identity)
    if (inherits(exact, "error")) status <- paste("Exact test unavailable:", conditionMessage(exact)) else {
      fisher <- exact$p.value
      status <- "Pearson chi-squared and two-sided Fisher exact; no simulated p-values"
    }
  }
  tibble(predictor = label, n_known = sum(known), n_missing = sum(!known), n_ptx = sum(outcome[known]),
    n_groups = nrow(tab), chisq_p_value = chi, fisher_two_sided_p_value = fisher,
    min_expected = expected, sparse_expected_counts = if (is.na(expected)) NA else expected < 5,
    test_status = status)
}

write_predictor_outputs <- function(cohort, private_dir, shareable_dir, write_qc = TRUE) {
  patients <- cohort %>% filter(!is.na(mrn)) %>% arrange(mrn, procedure_date) %>% group_by(mrn) %>% slice_head(n = 1) %>% ungroup()
  n_known <- sum(!is.na(patients$obesity))
  prevalence <- tibble(n_identifiable_patients = nrow(patients), n_obesity_known = n_known,
    n_obesity_positive = sum(patients$obesity %in% TRUE), n_obesity_unknown = sum(is.na(patients$obesity)),
    pct_obesity_among_known = if (n_known) 100 * sum(patients$obesity %in% TRUE) / n_known else NA_real_,
    pct_documented_obesity_all_patients = if (nrow(patients) && n_known) 100 * sum(patients$obesity %in% TRUE) / nrow(patients) else NA_real_)
  summarize <- function(data, variable) {
    data %>% mutate(group = if_else(is.na(.data[[variable]]), "Unknown", as.character(.data[[variable]]))) %>%
      group_by(group) %>% summarise(n_procedures = n(), n_ptx = sum(as_access_flag(pneumothorax) %in% TRUE), .groups = "drop") %>%
      mutate(pct_procedures = 100 * n_procedures / max(1, nrow(data)), pct_ptx = 100 * n_ptx / n_procedures)
  }
  readr::write_csv(prevalence, file.path(shareable_dir, "obesity_prevalence.csv"))
  readr::write_csv(summarize(cohort, "obesity"), file.path(shareable_dir, "obesity_ptx_summary.csv"))
  readr::write_csv(summarize(cohort, "lead_count"), file.path(shareable_dir, "lead_count_summary.csv"))
  readr::write_csv(bind_rows(predictor_ptx_test(cohort, "obesity", "Documented obesity", TRUE),
                            predictor_ptx_test(cohort, "lead_count", "New/attempted lead count")),
                    file.path(shareable_dir, "obesity_lead_count_ptx_tests.csv"))
  if (write_qc) readr::write_csv(cohort %>% filter(is.na(lead_count)) %>% select(any_of(c("mrn", "procedure_date", "database_rows", "note_procedures", "lead_count", "note_lead_count_needs_review"))),
                    file.path(private_dir, "lead_count_missing_review.csv"))
}

# Optional exploratory models only; the main script leaves its call commented.
# Firth penalization handles separation, but does not solve limited event counts,
# confounding, or repeated-procedure clustering. No missing values are imputed.
# Lead count is entered numerically (per additional inserted/attempted lead).
adjusted_access_models <- function(cohort) {
  if (!requireNamespace("logistf", quietly = TRUE)) stop("Optional adjusted models require install.packages('logistf').")
  raw <- if ("fluoroscopy_analysis" %in% names(cohort)) cohort$fluoroscopy_analysis else cohort$fluoroscopy_documented
  exposures <- list(Micropuncture = cohort$micropuncture, Ultrasound = cohort$ultrasound,
    Venogram = cohort$venogram, "Fluoroscopy without venogram" = fluoroscopy_without_venogram(as_access_flag(raw), as_access_flag(cohort$venogram)))
  bind_rows(lapply(names(exposures), function(name) {
    model_data <- data.frame(pneumothorax = as.integer(as_access_flag(cohort$pneumothorax)),
      exposure = as.integer(as_access_flag(exposures[[name]])), obesity = as.integer(as_access_flag(cohort$obesity)),
      lead_count = as.numeric(cohort$lead_count))
    model_data <- model_data[complete.cases(model_data), , drop = FALSE]
    result <- tibble(technique = name, n_complete = nrow(model_data), n_missing = nrow(cohort) - nrow(model_data),
      n_ptx = sum(model_data$pneumothorax), adjusted_or = NA_real_, ci_low = NA_real_, ci_high = NA_real_,
      p_value = NA_real_, model = "Firth logistic: access + documented obesity + numeric lead count",
      status = "Not estimable: absent outcome group or rank-deficient predictors")
    if (length(unique(model_data$pneumothorax)) < 2L) return(result)
    design <- model.matrix(~ exposure + obesity + lead_count, model_data)
    if (qr(design)$rank < ncol(design)) return(result)
    warnings <- character()
    fit <- tryCatch(withCallingHandlers(logistf::logistf(pneumothorax ~ exposure + obesity + lead_count,
      data = model_data, firth = TRUE, pl = TRUE), warning = function(w) {
        warnings <<- c(warnings, conditionMessage(w)); invokeRestart("muffleWarning")
      }), error = identity)
    if (inherits(fit, "error")) { result$status <- conditionMessage(fit); return(result) }
    result$adjusted_or <- exp(fit$coefficients["exposure"])
    result$ci_low <- exp(fit$ci.lower["exposure"])
    result$ci_high <- exp(fit$ci.upper["exposure"])
    result$p_value <- unname(fit$prob["exposure"])
    result$status <- if (length(warnings)) paste(unique(warnings), collapse = "; ") else "Fitted; exploratory and not cluster-adjusted"
    result
  }))
}
