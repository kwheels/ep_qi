"""Count new/attempted permanent transvenous lead insertions from performed items."""
import re
import unicodedata


def count_inserted_leads(items, extraction_flags=()):
    try:
        from .categorize_procedures import categorize
    except ImportError:
        from categorize_procedures import categorize
    identities, evidence, reasons = set(), [], []
    attempts = set()
    implant_without_leads = False
    roles = {}
    for item in items:
        text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", item)).strip()
        label = text.split(":", 1)[0]
        if re.search(r"\btemporar\w*\b|externalized|epicardial", text, re.I):
            continue
        if re.search(r"\bleads\b", label, re.I) and re.search(r"insert|implant|placement", label, re.I) and not re.search(r"remov|extract|abandon", label, re.I):
            reasons.append("Plural lead description requires review")
            evidence.append(text)
            continue
        category = categorize(label, text)
        if category == "attempted_transvenous_lead_implant":
            attempts.add(text.casefold())
        if category in {"transvenous_pacemaker_implant", "transvenous_icd_implant"}:
            implant_without_leads = True
        if category not in {"transvenous_lead_insertion", "attempted_transvenous_lead_implant"}:
            continue
        if re.search(r"\b(?:leads|two|three|four|[2-9])\b", label, re.I):
            reasons.append("Plural or numeric lead description requires review")
            evidence.append(text)
            continue
        serial = re.search(r"\bSN\s*[:#]?\s*([A-Z0-9-]+)", text, re.I)
        if serial and re.fullmatch(r"x+|redacted|unknown", serial.group(1), re.I):
            serial = None
        role_match = re.search(r"\b(atrial|right\s+ventricular|left\s+ventricular|RV|LV|RA|CS|LBBAP|His)\b", label, re.I)
        role = role_match.group(1).casefold() if role_match else "unspecified"
        role = {"rv": "right ventricular", "lv": "left ventricular", "ra": "atrial", "cs": "left ventricular"}.get(role, role)
        identity = "serial:" + serial.group(1).casefold() if serial else "item:" + text.casefold()
        identities.add(identity)
        roles.setdefault(role, set()).add(identity)
        evidence.append(text)
    for role, keys in roles.items():
        if len(keys) > 1 and any(key.startswith("item:") for key in keys):
            reasons.append("Multiple {} descriptions without distinct serial numbers".format(role))
    if any(flag in extraction_flags for flag in ("missing_procedures_section", "missing_anesthesia_boundary", "empty_procedures_section", "unbulleted_section_review_splitting")):
        reasons.append("Incomplete or unsplit procedures section")
    if implant_without_leads and not identities and not attempts:
        reasons.append("Device implantation listed without countable lead-insertion items")
    return dict(lead_count="" if reasons else len(identities), lead_count_needs_review=int(bool(reasons)),
                lead_count_review_reason="; ".join(dict.fromkeys(reasons)),
                lead_count_evidence=" | ".join(dict.fromkeys(evidence)),
                attempted_lead_insertion_items=len(attempts))


def lead_count_from_note(note):
    try:
        from .index_procedures import extract
    except ImportError:
        from index_procedures import extract
    items, _, flags = extract(note)
    return count_inserted_leads(items, flags)
