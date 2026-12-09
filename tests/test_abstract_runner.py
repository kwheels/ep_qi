"""End-to-end synthetic abstract script check; set RSCRIPT to a local Rscript."""
import csv
import datetime as dt
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path


class AbstractRunnerTests(unittest.TestCase):
    def test_complete_analysis_and_value_free_schemas(self):
        rscript = os.environ.get("RSCRIPT") or shutil.which("Rscript")
        if not rscript:
            self.skipTest("Rscript unavailable; set RSCRIPT to run the integration test")
        import openpyxl
        repo = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as directory:
            root = Path(directory)
            demo = root / "demographic_extraction_output"
            demo.mkdir()
            (demo / "long").mkdir()
            (root / "procedure_categories_v1").mkdir()

            def csv_file(path, headers, rows):
                with path.open("w", newline="", encoding="utf-8") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(headers)
                    writer.writerows(rows)

            def workbook(name, identifiers):
                book = openpyxl.Workbook()
                sheet = book.active
                sheet.append(["MRN", "PatientKey", "Pouch", "ProcedureDate", "ProcedureList", "us", "Venogram", "MicroPuncture"])
                for i in identifiers:
                    sheet.append([str(i).zfill(5), "synthetic-guid-" + str(i), "Unknown", dt.datetime(2024, 1, 1),
                                  "Lead Reposition" if i == 9 else "New Implant", i % 2 == 0, i % 3 == 0, i % 2 == 1])
                book.save(root / name)
                book.close()

            workbook("Micropuncture.xlsx", range(1, 11))
            workbook("manual_procedure_review.xlsx", [1, 11])
            csv_file(root / "access_technique_reviewed.csv", ["phi_mrn", "proc_date", "ultrasound_used", "venogram_used", "micropuncture_used", "fluoroscopy_used"],
                     [[str(i).zfill(5), "2024-01-01", int(i % 2 == 0), int(i % 3 == 0), 1, int(i % 3 != 0)] for i in range(1, 7)])
            csv_file(root / "procedure_categories_v1/procedure_eligibility.csv", ["mrn", "procedure_date", "note_access_eligible"],
                     [[str(i), "2024-01-01", 0 if i == 6 else 1] for i in range(1, 7)])
            (root / "procedure_inventory_v1").mkdir()
            csv_file(root / "procedure_inventory_v1/lead_counts.csv", ["mrn", "procedure_date", "lead_count", "lead_count_needs_review"],
                     [[str(i), "2024-01-01", 1 + i % 3, 0] for i in range(1, 7)])
            csv_file(demo / "long/Comorbidities.csv", ["MRN", "PatientID", "EncounterID", "Obesity"],
                     [[str(i), "synthetic-guid-" + str(i), str(i), int(i % 2 == 1)] for i in range(1, 12)] +
                     [["2", "synthetic-guid-2", "99", 1]])
            csv_file(root / "ptx_patients_clean.csv", ["mrn", "date_diagnosed"], [["1", "01/02/2024"], ["3", "01/03/2024"], ["7", "01/02/2024"]])
            csv_file(demo / "patients.csv", ["MRN", "PatientID", "PatientInfo__DOB", "DemographicInfo__Sex", "DemographicInfo__Ethnicity", "ClarityMedicalHistory__ProblemDescription"],
                     [[str(i).zfill(5), "synthetic-guid-" + str(i), "06/01/1950 00:00", "Female" if i % 2 else "Male", "Example ethnicity",
                       "SYNTHETIC_PRIVATE_DIAGNOSIS | Condition B"] for i in range(1, 12)])
            output = root / "hrs_abstract_output"
            (output / "private").mkdir(parents=True)
            csv_file(output / "private/noteonly_no_access_listed.csv", ["mrn", "procedure_date"],
                     [["00001", "2024-01-01"], ["00002", "2024-01-01"]])
            # Paths are R string literals, passed as a structured process argument.
            import json
            expression = ('options(hrs.data_dir=' + json.dumps(root.as_posix()) + '); '
                          'source("analysis/hrs_abstract_analysis.R")')
            environment = os.environ.copy()
            if os.environ.get("R_TEST_LIBRARY"):
                environment["R_LIBS_USER"] = os.environ["R_TEST_LIBRARY"]
            result = subprocess.run([rscript, "--vanilla", "-e", expression], cwd=str(repo), env=environment,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            with (output / "private/fluoroscopy_assumption_subset.csv").open(newline="", encoding="utf-8") as handle:
                frozen = list(csv.DictReader(handle))
            self.assertEqual([r["mrn"] for r in frozen], ["00001", "00002"])
            self.assertTrue((output / "private/tunneled_access_audit.csv").exists())
            for name in ["obesity_prevalence.csv", "obesity_ptx_summary.csv", "lead_count_summary.csv", "obesity_lead_count_ptx_tests.csv"]:
                self.assertTrue((output / "shareable" / name).exists())
            with (output / "shareable/obesity_prevalence.csv").open(newline="", encoding="utf-8") as handle:
                obesity_summary = next(csv.DictReader(handle))
            self.assertEqual(obesity_summary["n_obesity_positive"], "4")
            with (output / "shareable/cohort_counts.csv").open(newline="", encoding="utf-8") as handle:
                counts = next(csv.DictReader(handle))
            self.assertEqual(counts["included_procedures"], "5")
            self.assertEqual(counts["included_patients_with_valid_mrn"], "5")
            self.assertEqual(counts["included_without_note"], "0")
            self.assertEqual(counts["eligible_without_note"], "5")
            self.assertEqual(counts["included_procedures_with_ptx"], "2")
            self.assertEqual(counts["excluded_procedures_with_ptx"], "1")
            with (output / "private/final_procedure_dataset.csv").open(newline="", encoding="utf-8") as handle:
                self.assertEqual({r["mrn"] for r in csv.DictReader(handle)}, {str(i) for i in range(1, 6)})
            with (output / "shareable/demographics_summary.csv").open(newline="", encoding="utf-8") as handle:
                demographics = next(csv.DictReader(handle))
            self.assertEqual(demographics["n_age_known"], "5")
            self.assertEqual(demographics["mean_age"], "73")
            with (output / "shareable/access_chisquared.csv").open(newline="", encoding="utf-8") as handle:
                comparisons = list(csv.DictReader(handle))
            self.assertEqual(len(comparisons), 3)
            self.assertEqual(comparisons[0]["n_known"], "5")
            with (output / "shareable/access_chisquared_completedemo.csv").open(newline="", encoding="utf-8") as handle:
                complete = list(csv.DictReader(handle))
            with (output / "shareable/access_chisquared_noteonly.csv").open(newline="", encoding="utf-8") as handle:
                noteonly = list(csv.DictReader(handle))
            self.assertEqual(complete[0]["n_known"], "5")
            self.assertEqual(noteonly[0]["n_known"], "5")
            self.assertEqual(len(noteonly), 4)
            self.assertEqual([r["technique"] for r in noteonly], ["Micropuncture", "Ultrasound", "Venogram", "Fluoroscopy without venogram"])
            self.assertEqual(len(complete), 3)
            for suffix, expected_rows in [("", 12), ("_completedemo", 12), ("_noteonly", 19)]:
                with (output / "shareable" / ("access_combination_chisquared" + suffix + ".csv")).open(newline="", encoding="utf-8") as handle:
                    combinations = list(csv.DictReader(handle))
                self.assertEqual(len(combinations), expected_rows)
                self.assertEqual({r["definition"] for r in combinations}, {"Exact pattern", "At least these techniques"})
            self.assertTrue((output / "shareable/access_sensitivity_cohort_counts.csv").exists())
            self.assertTrue((output / "private/noteonly_no_access_listed.csv").exists())
            self.assertTrue((output / "private/noteonly_no_technique_listed.csv").exists())
            self.assertTrue((output / "shareable/noteonly_access_coverage.csv").exists())
            self.assertTrue((output / "shareable/cephalic_cutdown_summary.csv").exists())
            for stem in ["access_ptx", "access_ptx_completedemo", "access_ptx_noteonly"]:
                for extension in ["pdf", "png"]:
                    image_path = output / "shareable" / (stem + "." + extension)
                    self.assertGreater(image_path.stat().st_size, 1000)
                    if extension == "png":
                        self.assertEqual(struct.unpack(">II", image_path.read_bytes()[16:24]), (1500, 1500))
            redraw_expression = ('options(hrs.output_dir=' + json.dumps(output.as_posix()) + '); '
                                 'source("analysis/plot_access_results.R"); source("analysis/analyze_access_combinations.R"); '
                                 'source("analysis/analyze_obesity_leads.R")')
            redraw = subprocess.run([rscript, "--vanilla", "-e", redraw_expression], cwd=str(repo), env=environment,
                                    capture_output=True, text=True)
            self.assertEqual(redraw.returncode, 0, redraw.stdout + redraw.stderr)
            # Simulate RStudio source() from a working directory outside ep_qi.
            outside_expression = ('options(hrs.output_dir=' + json.dumps(output.as_posix()) + '); source(' +
                                  json.dumps((repo / "analysis/analyze_access_combinations.R").as_posix()) + ')')
            outside = subprocess.run([rscript, "--vanilla", "-e", outside_expression], cwd=str(root), env=environment,
                                     capture_output=True, text=True)
            self.assertEqual(outside.returncode, 0, outside.stdout + outside.stderr)
            # Direct --file execution has no source() frame (ofile is NULL).
            profile = root / "cli_test_profile.R"
            profile.write_text('options(hrs.data_dir=' + json.dumps(root.as_posix()) +
                               ', hrs.output_dir=' + json.dumps(output.as_posix()) + ')\n', encoding="utf-8")
            cli_environment = environment.copy()
            cli_environment["R_PROFILE_USER"] = str(profile)
            for filename in ["analyze_obesity_leads.R", "analyze_access_combinations.R"]:
                cli_run = subprocess.run([rscript, "--no-site-file", "--no-environ", "--no-save", "--no-restore",
                                          str(repo / "analysis" / filename)], cwd=str(root), env=cli_environment,
                                         capture_output=True, text=True)
                self.assertEqual(cli_run.returncode, 0, cli_run.stdout + cli_run.stderr)
            for path in (output / "shareable").glob("*"):
                if path.suffix in {".pdf", ".png"}:
                    self.assertGreater(path.stat().st_size, 1000)
                    continue
                self.assertNotIn("SYNTHETIC_PRIVATE_DIAGNOSIS", path.read_text(encoding="utf-8"))
                self.assertNotIn("synthetic-guid-", path.read_text(encoding="utf-8"))
            self.assertTrue((output / "private/diagnosis_terms_for_review.csv").exists())
            # Package real synthetic inputs/results, relocate it, then rerun
            # without any dependency on the original repository/data paths.
            from scripts.package_amrish_share import build_package
            notes = root / "selected_notes.csv"
            csv_file(notes, ["phi_mrn", "proc_date", "full_note"],
                     [["00001", "2024-01-01", "PROCEDURES PERFORMED:\n- Atrial lead insertion\nANESTHESIA: General"]])
            bundle = build_package(repo, root, output)
            relocated = root / "relocated_amrish_share"
            bundle.resolve().relative_to(root.resolve())
            relocated.resolve().relative_to(root.resolve())
            bundle.rename(relocated)
            rerun = subprocess.run([rscript, "--vanilla", str(relocated / "run_analysis.R")],
                                   cwd=str(root), env=environment, capture_output=True, text=True)
            self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
            with (relocated / "rerun_results/shareable/cohort_counts.csv").open(newline="", encoding="utf-8") as handle:
                reproduced = next(csv.DictReader(handle))
            self.assertEqual(reproduced["included_procedures"], counts["included_procedures"])
            self.assertEqual(reproduced["included_procedures_with_ptx"], counts["included_procedures_with_ptx"])
            self.assertFalse((relocated / "snapshot").exists())
            self.assertFalse((relocated / "code/tests").exists())
            self.assertFalse((relocated / "rerun_results/private").exists())
            self.assertFalse((relocated / "rerun_results/shareable/final_dataset_schema.csv").exists())
            self.assertFalse((relocated / "rerun_results/shareable/access_obesity_lead_adjusted.csv").exists())
            self.assertTrue((relocated / "rerun_results/shareable/obesity_prevalence.csv").exists())
            self.assertTrue((relocated / "rerun_results/shareable/lead_count_summary.csv").exists())
            results = relocated / "rerun_results/shareable"
            self.assertTrue((results / "access_chisquared_noteonly.csv").exists())
            for extra in ["access_chisquared.csv", "access_chisquared_completedemo.csv",
                          "access_combination_chisquared.csv", "access_combination_chisquared_completedemo.csv",
                          "access_sensitivity_cohort_counts.csv", "access_ptx.png", "access_ptx_completedemo.png"]:
                self.assertFalse((results / extra).exists(), extra)
            with (results / "access_chisquared_noteonly.csv").open(newline="", encoding="utf-8") as handle:
                self.assertEqual([row["technique"] for row in csv.DictReader(handle)],
                                 ["Micropuncture", "Ultrasound", "Venogram", "Fluoroscopy without venogram"])
            # Custom external data/output paths, with spaces, sourced from an
            # unrelated working directory as in a non-Armis RStudio session.
            external_data = root / "external inputs"
            external_results = root / "external results"
            (relocated / "data").resolve().relative_to(root.resolve())
            external_data.resolve().relative_to(root.resolve())
            (relocated / "data").rename(external_data)
            config_text = ('amrish_paths <- list(data_dir=' + json.dumps(external_data.as_posix()) +
                           ', output_dir=' + json.dumps(external_results.as_posix()) + ')\n')
            (relocated / "paths.R").write_text(config_text, encoding="utf-8")
            custom_expression = 'source(' + json.dumps((relocated / "run_analysis.R").as_posix()) + ')'
            custom = subprocess.run([rscript, "--vanilla", "-e", custom_expression], cwd=str(root),
                                    env=environment, capture_output=True, text=True)
            self.assertEqual(custom.returncode, 0, custom.stdout + custom.stderr)
            with (external_results / "shareable/cohort_counts.csv").open(newline="", encoding="utf-8") as handle:
                custom_counts = next(csv.DictReader(handle))
            self.assertEqual(custom_counts["included_procedures"], counts["included_procedures"])
            self.assertEqual(custom_counts["included_procedures_with_ptx"], counts["included_procedures_with_ptx"])


if __name__ == "__main__":
    unittest.main()
