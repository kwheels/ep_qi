#!/usr/bin/env python3
"""Refresh lead counts without replacing reviewed access/eligibility files. Python 3.6+."""
import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
try:
    from .lead_counts import lead_count_from_note
    from .reconcile_access import mrn_text, date_text, write_csv
except ImportError:
    from lead_counts import lead_count_from_note
    from reconcile_access import mrn_text, date_text, write_csv


def run(source, output):
    if source.resolve() in {output.resolve(), output.with_name("lead_count_review.csv").resolve(), output.with_name("lead_count_rejected.csv").resolve()}:
        raise ValueError("Input and output must differ.")
    limit = sys.maxsize
    while True:
        try:
            csv.field_size_limit(limit)
            break
        except OverflowError:
            limit //= 10
    groups = defaultdict(list)
    rejected = []
    with source.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        headers = reader.fieldnames or []
        mrn_col = next((c for c in ("phi_mrn", "mrn_norm", "mrn") if c in headers), None)
        date_col = next((c for c in ("proc_date", "procedure_date") if c in headers), None)
        if not mrn_col or not date_col or "full_note" not in headers:
            raise ValueError("Expected MRN, procedure date and full_note columns.")
        for number, row in enumerate(reader, 2):
            try:
                key = (mrn_text(row[mrn_col]).lstrip("0") or "0", date_text(row[date_col]))
            except ValueError:
                rejected.append(dict(source_row=number, reason="Invalid MRN or procedure date"))
                continue
            groups[key].append(dict(source_row=number, **lead_count_from_note(row["full_note"])))
    result = []
    for (mrn, date), rows in sorted(groups.items()):
        counts = {r["lead_count"] for r in rows if r["lead_count"] != ""}
        attempts = {r["attempted_lead_insertion_items"] for r in rows}
        review = len(counts) != 1 or any(r["lead_count_needs_review"] for r in rows)
        reasons = {r["lead_count_review_reason"] for r in rows} - {""}
        if len(counts) > 1:
            reasons.add("Conflicting candidate-report counts")
        result.append(dict(mrn=mrn, procedure_date=date, lead_count=next(iter(counts)) if not review else "",
                           lead_count_needs_review=int(review), lead_count_conflict=int(len(counts) > 1),
                           lead_count_source_values=" | ".join(str(v) for v in sorted(counts)),
                           attempted_lead_insertion_items=next(iter(attempts)) if len(attempts) == 1 else "",
                           lead_count_review_reason="; ".join(sorted(reasons)),
                           source_rows="; ".join(str(r["source_row"]) for r in rows)))
    if not result:
        raise ValueError("No valid procedure keys.")
    output.parent.mkdir(parents=True, exist_ok=True)
    write_csv(output, list(result[0]), result, overwrite=True)
    write_csv(output.with_name("lead_count_review.csv"), list(result[0]), [r for r in result if r["lead_count_needs_review"]], overwrite=True)
    write_csv(output.with_name("lead_count_rejected.csv"), ["source_row", "reason"], rejected, overwrite=True)
    print("Procedures: {}; counts needing review: {}; invalid keys: {}".format(len(result), sum(r["lead_count_needs_review"] for r in result), len(rejected)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--output", type=Path, default=Path("/home/kwheels/cied_complications/procedure_inventory_v1/lead_counts.csv"))
    args = parser.parse_args()
    run(args.input, args.output)


if __name__ == "__main__":
    main()
