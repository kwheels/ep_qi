import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from scripts.package_amrish_share import build_package


class SharePackageTests(unittest.TestCase):
    def fixture(self, root):
        repo, data = root / "repo", root / "data"
        output = data / "hrs_abstract_output"
        for folder in [repo / "analysis", repo / "scripts", repo / "tests", repo / "docs",
                       repo / "demographic_extraction", output / "private", output / "shareable",
                       data / "demographic_extraction_output/long", data / "procedure_categories_v1"]:
            folder.mkdir(parents=True, exist_ok=True)
        for name in ["README.md", "AGENTS.md", "CHANGELOG.md", "requirements.txt"]:
            (repo / name).write_text("Synthetic fixture\n")
        for name in ["hrs_abstract_analysis.R", "note_merge_helpers.R", "abstract_helpers.R", "predictor_helpers.R", "access_figures.R"]:
            (repo / "analysis" / name).write_text("# synthetic\n")
        (repo / ".env").write_text("DO_NOT_PACKAGE=secret\n")
        for name in ["Micropuncture.xlsx", "manual_procedure_review.xlsx", "access_technique_reviewed.csv", "ptx_patients_clean.csv"]:
            (data / name).write_bytes(b"synthetic input\n")
        (data / "demographic_extraction_output/patients.csv").write_text("MRN,PatientID\n00123,synthetic\n")
        (data / "demographic_extraction_output/long/Comorbidities.csv").write_text("MRN,Obesity\n00123,1\n")
        (data / "demographic_extraction_output/long/UnusedMedications.csv").write_text("DO_NOT_PACKAGE\n")
        (data / "procedure_categories_v1/procedure_eligibility.csv").write_text("mrn,procedure_date,note_access_eligible\n123,2024-01-01,1\n")
        (output / "demographic_field_map.csv").write_text("variable,source_file,column\ndob,patients.csv,DOB\nrace,NA,NA\n")
        (output / "private/final_procedure_dataset.csv").write_text("mrn,procedure_date\n123,2024-01-01\n")
        (output / "private/noteonly_no_access_listed.csv").write_text("mrn,procedure_date\n123,2024-01-01\n")
        (output / "shareable/results.csv").write_text("n\n1\n")
        notes = data / "notes.csv"
        notes.write_text("mrn,full_note\n123,SYNTHETIC NARRATIVE\n")
        return repo, data, output, notes

    def test_manifest_selection_replacement_and_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            repo, data, output, notes = self.fixture(Path(directory))
            bundle = build_package(repo, data, output, notes_file=notes)
            self.assertEqual(bundle.name, "amrish_share")
            self.assertFalse((bundle / "code/.env").exists())
            self.assertFalse((bundle / "data/demographic_extraction_output/long/UnusedMedications.csv").exists())
            with (bundle / "manifest.csv").open(newline="") as handle:
                manifest = list(csv.DictReader(handle))
            for row in manifest:
                self.assertEqual(hashlib.sha256((bundle / row["path"]).read_bytes()).hexdigest(), row["sha256"])
                self.assertTrue(row["why_included"])
            self.assertIn("123,2024-01-01", (bundle / "data/fluoroscopy_assumption_subset.csv").read_text())
            self.assertTrue(json.loads((bundle / "PACKAGE_INFO.json").read_text())["identifiable_data"])
            verified = subprocess.run([sys.executable, str(bundle / "verify_package.py")], capture_output=True, text=True)
            self.assertEqual(verified.returncode, 0, verified.stdout + verified.stderr)
            custom_config = 'amrish_paths <- list(data_dir="other_data", output_dir="custom_results")\n'
            (bundle / "paths.R").write_text(custom_config)
            configured = subprocess.run([sys.executable, str(bundle / "verify_package.py")], capture_output=True, text=True)
            self.assertEqual(configured.returncode, 0, configured.stdout + configured.stderr)
            self.assertIn("Edited path configuration", configured.stdout)
            (bundle / "snapshot/shareable/results.csv").write_text("changed\n")
            changed = subprocess.run([sys.executable, str(bundle / "verify_package.py")], capture_output=True, text=True)
            self.assertNotEqual(changed.returncode, 0)
            with self.assertRaises(FileExistsError):
                build_package(repo, data, output, notes_file=notes)
            (bundle / "amrish_notes.txt").write_text("preserve")
            (output / "shareable/results.csv").write_text("n\n2\n")
            build_package(repo, data, output, notes_file=notes, replace=True)
            self.assertEqual((bundle / "paths.R").read_text(), custom_config)
            self.assertEqual((bundle / "amrish_notes.txt").read_text(), "preserve")
            self.assertEqual((bundle / "snapshot/shareable/results.csv").read_text(), "n\n2\n")
            self.assertEqual(notes.read_text(), "mrn,full_note\n123,SYNTHETIC NARRATIVE\n")

    def test_missing_inputs_and_traversal_fail_before_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            repo, data, output, notes = self.fixture(Path(directory))
            (output / "demographic_field_map.csv").write_text("source_file\n../outside.csv\n")
            with self.assertRaises(ValueError):
                build_package(repo, data, output, notes_file=notes)
            self.assertFalse((output / "amrish_share").exists())
            (output / "demographic_field_map.csv").write_text("source_file\npatients.csv\n")
            notes.unlink()
            with self.assertRaises(FileNotFoundError):
                build_package(repo, data, output, notes_file=notes)
            self.assertFalse((output / "amrish_share").exists())


if __name__ == "__main__":
    unittest.main()
