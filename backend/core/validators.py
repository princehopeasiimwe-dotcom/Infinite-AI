"""Shape validation for the JSON fields (profile sections and generated document content).

Anything the API stores must be safe for the PDF/DOCX renderers to read later, so we accept only
the known keys with text values and drop everything else.
"""
import json

from rest_framework import serializers

SHORT_MAX = 300
LONG_MAX = 4000
MAX_CONTENT_BYTES = 100_000
LONG_KEYS = {"description", "details", "professional_summary"}

ENTRY_KEYS = {
    "education": ("degree", "institution", "location", "start_date", "end_date", "details"),
    "experience": ("role", "company", "location", "start_date", "end_date", "description", "bullets"),
    "projects": ("title", "role", "start_date", "end_date", "description", "bullets"),
    "references": ("name", "position", "company", "contact"),
}
STRING_LIST_KEYS = ("skills", "certifications", "languages")


def clean_text(value, label, max_len=SHORT_MAX):
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise serializers.ValidationError(f"{label} must be text.")
    value = str(value).strip()
    if len(value) > max_len:
        raise serializers.ValidationError(f"{label} is too long (maximum {max_len} characters).")
    return value


def clean_string_list(value, label, max_items=60, max_len=SHORT_MAX):
    if value is None or value == "":
        return []
    if not isinstance(value, list):
        raise serializers.ValidationError(f"{label} must be a list.")
    if len(value) > max_items:
        raise serializers.ValidationError(f"{label} has too many items (maximum {max_items}).")
    cleaned = (clean_text(v, label, max_len) for v in value)
    return [v for v in cleaned if v]


def clean_entries(value, label, keys, max_items=30):
    if value is None or value == "":
        return []
    if not isinstance(value, list):
        raise serializers.ValidationError(f"{label} must be a list.")
    if len(value) > max_items:
        raise serializers.ValidationError(f"{label} has too many entries (maximum {max_items}).")
    out = []
    for item in value:
        if not isinstance(item, dict):
            raise serializers.ValidationError(f"Each {label} entry must be an object.")
        entry = {}
        for key in keys:
            if key not in item:
                continue
            if key == "bullets":
                entry[key] = clean_string_list(item[key], f"{label} bullets", 20, 500)
            else:
                entry[key] = clean_text(item[key], f"{label} {key}", LONG_MAX if key in LONG_KEYS else SHORT_MAX)
        if any(entry.values()):  # silently drop blank rows left by the "+ Add" button
            out.append(entry)
    return out


def clean_profile_list(field, value):
    """Validate one list-type profile field by name."""
    if field in STRING_LIST_KEYS:
        return clean_string_list(value, field.capitalize())
    return clean_entries(value, field.capitalize(), ENTRY_KEYS[field])


def _check_size(value, label):
    if len(json.dumps(value, ensure_ascii=False)) > MAX_CONTENT_BYTES:
        raise serializers.ValidationError(f"{label} is too large.")


def clean_cv_content(value):
    if not isinstance(value, dict):
        raise serializers.ValidationError("CV content must be an object.")
    _check_size(value, "CV content")
    out = {}
    if "professional_summary" in value:
        out["professional_summary"] = clean_text(value["professional_summary"], "Professional summary", LONG_MAX)
    for key in ("target_role", "target_company", "ai_notice"):
        if key in value:
            out[key] = clean_text(value[key], key)
    for key in STRING_LIST_KEYS:
        if key in value:
            out[key] = clean_string_list(value[key], key.capitalize())
    for key, keys in ENTRY_KEYS.items():
        if key in value:
            out[key] = clean_entries(value[key], key.capitalize(), keys)
    return out


def clean_letter_content(value):
    if not isinstance(value, dict):
        raise serializers.ValidationError("Letter content must be an object.")
    _check_size(value, "Letter content")
    out = {}
    for key in ("date", "recipient", "recipient_address", "subject", "greeting", "closing", "signature", "ai_notice"):
        if key in value:
            out[key] = clean_text(value[key], key.capitalize(), LONG_MAX if key == "ai_notice" else SHORT_MAX)
    if "paragraphs" in value:
        out["paragraphs"] = clean_string_list(value["paragraphs"], "Paragraphs", 15, LONG_MAX)
    return out