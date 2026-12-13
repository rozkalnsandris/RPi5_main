# V3 filter rule contract from Kids filter_rules.py and filter_model.py.
# No network, application imports, mutations or evaluation.
import json
import re
import unicodedata

_FILTER_SCHEMA = """CREATE TABLE filter_rules (
    profile TEXT PRIMARY KEY NOT NULL CHECK(profile IN ('profile-1','profile-2')),
    revision INTEGER NOT NULL CHECK(typeof(revision)='integer' AND revision>=0),
    payload TEXT NOT NULL CHECK(length(payload)<=32768)
)"""
_FILTER_FIELDS = {"blocked_channels", "allowed_channels", "blocked_videos", "keywords",
                  "allowed_languages", "blocked_categories"}


def validate_v3(db):
    rows = db.execute("SELECT profile,revision,payload FROM filter_rules ORDER BY profile").fetchall()
    if [row[0] for row in rows] != ["profile-1", "profile-2"]:
        raise ValueError("invalid filter profiles")
    for _, revision, raw in rows:
        if type(revision) is not int or not 0 <= revision < 2**63 - 1:
            raise ValueError("invalid filter revision")
        if type(raw) is not str or len(raw) > 32768:
            raise ValueError("invalid filter payload")
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError) as err:
            raise ValueError("invalid filter JSON") from err
        if type(data) is not dict or set(data) != _FILTER_FIELDS | {"max_seconds"}:
            raise ValueError("invalid filter fields")
        for field in _FILTER_FIELDS:
            values = data[field]
            if type(values) is not list or len(values) > 32:
                raise ValueError("invalid filter list")
            for value in values:
                if (type(value) is not str or not 1 <= len(value) <= 80
                        or any(unicodedata.category(c).startswith("C") for c in value)):
                    raise ValueError("invalid filter item")
                if field in ("blocked_channels", "allowed_channels", "blocked_videos"):
                    pattern = r"[A-Za-z0-9_-]{11}" if field == "blocked_videos" else r"UC[A-Za-z0-9_-]{22}"
                    if not re.fullmatch(pattern, value):
                        raise ValueError("invalid filter identifier")
                elif field in ("keywords", "allowed_languages"):
                    if value != unicodedata.normalize("NFKC", value).casefold().strip():
                        raise ValueError("noncanonical filter item")
                    if field == "allowed_languages" and not re.fullmatch(r"[a-z]{2,3}(?:-[a-z0-9]{2,8}){0,3}", value):
                        raise ValueError("invalid filter language")
                elif not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", value):
                    raise ValueError("invalid filter category")
            if values != sorted(set(values)):
                raise ValueError("noncanonical filter list")
        seconds = data["max_seconds"]
        if seconds is not None and (type(seconds) is not int or not 1 <= seconds <= 86400):
            raise ValueError("invalid filter duration")
        if json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":")) != raw:
            raise ValueError("noncanonical filter JSON")
