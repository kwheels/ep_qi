import csv
import tempfile
import unittest
from pathlib import Path
from scripts.lead_counts import lead_count_from_note
from scripts.extract_lead_counts import run


def note(items):
    return "PROCEDURES PERFORMED:\n- " + "\n- ".join(items) + "\nANESTHESIA: General"


class LeadCountTests(unittest.TestCase):
    def test_three_inserted_not_removed_and_duplicate_sections(self):
        text = note(["ICD insertion: Synthetic CRT-D", "Atrial lead insertion: Lead SN:A111",
                     "Right ventricular lead insertion: Lead SN:R111", "Left ventricular lead insertion: Lead SN:L111",
                     "Lead extraction: RV lead SN:OLD", "Device interrogation and programming"])
        self.assertEqual(lead_count_from_note(text)["lead_count"], 3)
        self.assertEqual(lead_count_from_note(text + "\n" + text)["lead_count"], 3)

    def test_noninsertions_uncertainty_and_distinct_leads(self):
        self.assertEqual(lead_count_from_note(note(["Lead extraction", "Lead repair", "Lead reposition"]))["lead_count"], 0)
        self.assertEqual(lead_count_from_note(note(["Lead insertion: Medtronic Sub-Q Lead 6996SQ"]))["lead_count"], 0)
        self.assertEqual(lead_count_from_note(note(["Dual chamber leadless pacemaker implant: Aveir"]))["lead_count"], 0)
        attempted = lead_count_from_note(note(["Unsuccessful CS lead implantation", "Atrial lead insertion", "Right ventricular lead insertion"]))
        self.assertEqual(attempted["lead_count"], 3)
        self.assertEqual(attempted["attempted_lead_insertion_items"], 1)
        self.assertEqual(lead_count_from_note(note(["Pacemaker insertion"]))["lead_count"], "")
        self.assertEqual(lead_count_from_note("No section")["lead_count"], "")
        self.assertEqual(lead_count_from_note(note(["Insertion of two leads"]))["lead_count"], "")
        self.assertEqual(lead_count_from_note(note(["Right ventricular lead insertion: SN:R111", "Right ventricular lead insertion: SN:R222"]))["lead_count"], 2)

    def test_conflicting_candidate_reports_are_not_summed(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / "notes.csv", Path(folder) / "counts.csv"
            with source.open("w", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["phi_mrn", "proc_date", "full_note"])
                writer.writerow(["00123", "2024-01-01", note(["Atrial lead insertion"])])
                writer.writerow(["123", "2024-01-01", note(["Atrial lead insertion", "Right ventricular lead insertion"])])
            run(source, output)
            with output.open(newline="", encoding="utf-8") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["lead_count"], "")
            self.assertEqual(row["lead_count_source_values"], "1 | 2")
            self.assertEqual(row["lead_count_conflict"], "1")


if __name__ == "__main__":
    unittest.main()
