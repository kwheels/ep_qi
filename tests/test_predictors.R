suppressPackageStartupMessages({library(dplyr); library(stringr); library(readr); library(lubridate)})
source("analysis/note_merge_helpers.R")
source("analysis/predictor_helpers.R")
root <- tempfile("predictors_")
dir.create(root)
path <- file.path(root, "Comorbidities.csv")
write_csv(tibble(MRN = c("00123", "123", "456", "456", "789", "900", "900", NA),
  PatientID = "synthetic", EncounterID = as.character(1:8), Obesity = c("0", "1", "0", "0", NA, "0", "2", "1")), path)
obesity <- load_obesity(path)
stopifnot(nrow(obesity$data) == 4, obesity$data$obesity[obesity$data$mrn == "123"],
          !obesity$data$obesity[obesity$data$mrn == "456"], is.na(obesity$data$obesity[obesity$data$mrn == "789"]),
          is.na(obesity$data$obesity[obesity$data$mrn == "900"]), nrow(obesity$qc) == 2)
cohort <- tibble(mrn = c("123", "456", "999", "123"), procedure_date = as.Date("2024-01-01") + 0:3,
                 lead_count = NA_real_, pneumothorax = c(1L, 0L, 0L, 0L))
lead_file <- file.path(root, "lead_counts.csv")
write_csv(tibble(mrn = c("123", "456", "123"), procedure_date = cohort$procedure_date[c(1, 2, 4)],
                 lead_count = c(3, 1, 2), lead_count_needs_review = c(0, 0, 1)), lead_file)
enriched <- add_predictors(cohort, obesity, lead_file)
stopifnot(nrow(enriched) == 4, enriched$lead_count[1] == 3, enriched$lead_count[2] == 1,
          all(is.na(enriched$lead_count[3:4])), is.na(enriched$obesity[3]))
binary <- tibble(obesity = c(rep(FALSE, 10), rep(TRUE, 10)), pneumothorax = c(1L, rep(0L, 9), 1L, 1L, rep(0L, 8)))
test <- predictor_ptx_test(binary, "obesity", "Obesity", TRUE)
hand <- matrix(c(9, 1, 8, 2), nrow = 2, byrow = TRUE)
stopifnot(isTRUE(all.equal(test$fisher_two_sided_p_value, fisher.test(hand, alternative = "two.sided")$p.value)))
stopifnot(isTRUE(all.equal(test$chisq_p_value, suppressWarnings(chisq.test(hand, correct = FALSE)$p.value))))
binary$lead_count <- rep(1:2, each = 10)
stopifnot(isTRUE(all.equal(predictor_ptx_test(binary, "lead_count", "Leads")$fisher_two_sided_p_value, test$fisher_two_sided_p_value)))
three_group <- tibble(lead_count = rep(1:3, each = 6), pneumothorax = c(1L, rep(0L, 5), 1L, 1L, rep(0L, 10)))
three_test <- predictor_ptx_test(three_group, "lead_count", "Leads")
stopifnot(three_test$n_groups == 3, isTRUE(all.equal(three_test$fisher_two_sided_p_value,
  fisher.test(table(three_group$lead_count, three_group$pneumothorax), alternative = "two.sided")$p.value)))
binary$pneumothorax <- 0L
stopifnot(is.na(predictor_ptx_test(binary, "obesity", "Obesity", TRUE)$fisher_two_sided_p_value))
write_predictor_outputs(enriched, root, root)
prevalence <- read_csv(file.path(root, "obesity_prevalence.csv"), show_col_types = FALSE)
stopifnot(prevalence$n_identifiable_patients == 3, prevalence$n_obesity_known == 2,
          prevalence$n_obesity_positive == 1, prevalence$pct_obesity_among_known == 50)
message("Synthetic obesity/lead predictor checks passed.")
