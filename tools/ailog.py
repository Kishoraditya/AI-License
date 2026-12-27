#!/usr/bin/env python3
"""Append to and verify the public AI access log.

Standard library only, so anyone can read this file and run it.

    python tools/ailog.py verify
    python tools/ailog.py verify --previous an-older-copy.jsonl
    python tools/ailog.py check-receipt receipt.json
    python tools/ailog.py add record.json --vault ~/ai-access-vault   (owner)
    python tools/ailog.py redact RECEIPT --reason "erasure request"   (owner)
    python tools/ailog.py verify-org RECEIPT                          (owner)
    python tools/ailog.py checkpoint                                  (owner)

The format is specified in docs/SPEC.md.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import secrets
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "log" / "entries.jsonl"
CHECKPOINTS = ROOT / "checkpoints"
PROJECTS = ROOT / "projects.json"

FORMAT = 1
ALG = "sha256"
GENESIS = "0" * 64
USES = (
    "Reading or answering questions",
    "Coding assistance",
    "Review or testing",
    "Search or indexing",
    "Research",
    "Training or fine-tuning",
    "Evaluation or benchmarking",
    "Other",
)
OPERATOR_TYPES = ("Individual", "Organisation")
VERIFICATIONS = ("github-account", "email")

# The full record. Everything here is hashed into the fingerprint.
RECORD_FIELDS = (
    "project", "material", "ai_system", "provider", "model", "use",
    "operator_type", "organisation", "operator_ref", "verification",
    "submitted", "license", "license_sha256", "accepted",
)
# Copied into the public log. operator_ref, the operator's account or contact,
# is deliberately absent.
PUBLIC_FIELDS = (
    "project", "material", "ai_system", "provider", "model", "use",
    "operator_type", "organisation", "verification", "license",
    "license_sha256",
)
RECORD_KEYS = {
    "v", "seq", "type", "date", "receipt", "fingerprint", "alg", "prev",
    "hash", *PUBLIC_FIELDS,
}
REDACTED_KEYS = {"v", "seq", "type", "receipt", "alg", "prev", "hash"}
AMEND_KEYS = {
    "v", "seq", "type", "date", "receipt", "reason", "alg", "prev", "hash",
}
LIMITS = {
    "project": 60, "material": 120, "ai_system": 200, "provider": 120,
    "model": 200, "organisation": 120,
}
SAFE_PUNCTUATION = frozenset(" .,:/()+&'*#-_")


class LogError(Exception):
    """The log or a record is not valid."""


def canonical(obj: dict) -> bytes:
    """Return the exact bytes that get hashed (docs/SPEC.md, "Canonical form")."""
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def entry_hash(entry: dict) -> str:
    return sha256(canonical({k: v for k, v in entry.items() if k != "hash"}))


def fingerprint(record: dict, salt: str) -> str:
    """Bind a record to a secret random salt; useless once the salt is gone."""
    return sha256(canonical({"record": record, "salt": salt}))


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def load_projects(path: Path = PROJECTS) -> dict:
    return json.loads(path.read_text("utf-8"))


def clean(value: object) -> str:
    return unicodedata.normalize("NFC", str(value or "")).strip()


def is_safe_text(value: str) -> bool:
    """Letters of any script, digits and plain punctuation only.

    Refuses markup, line breaks, '@' and invisible or direction-changing
    characters. Combining marks are allowed because Hindi and many other
    scripts need them.
    """
    return bool(value) and all(
        c in SAFE_PUNCTUATION or unicodedata.category(c)[0] in "LMN" for c in value)


def split_uses(value: object) -> tuple[list[str], bool]:
    """Return the chosen purposes in listed order, and whether all are listed."""
    parts = value if isinstance(value, list) else str(value or "").split(",")
    chosen = {clean(part) for part in parts} - {""}
    return [use for use in USES if use in chosen], chosen <= set(USES)


def validate_fields(fields: dict, projects: dict) -> tuple[dict, list[str]]:
    """Check submitted fields. Returns the cleaned fields and any problems."""
    out: dict = {}
    problems: list[str] = []
    required = ("project", "material", "ai_system", "provider")
    for name, limit in LIMITS.items():
        value = clean(fields.get(name))
        label = name.replace("_", " ")
        if not value:
            if name in required:
                problems.append(f"The {label} is missing.")
        elif len(value) > limit:
            problems.append(f"The {label} is longer than {limit} characters.")
        elif not is_safe_text(value):
            problems.append(
                f"The {label} may only use letters, digits, spaces and "
                "simple punctuation (no links, markup or email addresses)."
            )
        elif "://" in value or value.lower().startswith("www."):
            problems.append(f"The {label} must not contain a link.")
        out[name] = value
    out["model"] = out["model"] or "Not known"
    if out["project"] and out["project"] not in projects:
        known = ", ".join(sorted(projects))
        problems.append(f"The project must be one of: {known}.")
    uses, listed = split_uses(fields.get("use"))
    out["use"] = ", ".join(uses)
    if not uses or not listed:
        problems.append("Choose one or more of the listed purposes.")
    out["operator_type"] = clean(fields.get("operator_type"))
    if out["operator_type"] not in OPERATOR_TYPES:
        problems.append("State whether the operator is an individual or an organisation.")
    if out["operator_type"] == "Organisation" and not out["organisation"]:
        problems.append("An organisation must give its legal name.")
    if out["operator_type"] == "Individual" and out["organisation"]:
        problems.append("Leave the organisation name empty when filing as an individual.")
    if fields.get("accepted") is not True:
        problems.append("The license terms must be accepted.")
    out["accepted"] = fields.get("accepted") is True
    return out, problems


def make_record(fields: dict, projects: dict, operator_ref: str,
                verification: str, submitted: str) -> dict:
    """Build the full record from validated fields."""
    out, problems = validate_fields(fields, projects)
    if verification not in VERIFICATIONS:
        problems.append("Unknown verification type.")
    if not clean(operator_ref):
        problems.append("A way to contact the operator is missing.")
    if problems:
        raise LogError(" ".join(problems))
    project = projects[out["project"]]
    out.update(
        operator_ref=clean(operator_ref), verification=verification,
        submitted=submitted, license=project["license"],
        license_sha256=project["license_sha256"],
    )
    return {k: out[k] for k in RECORD_FIELDS}


def make_receipt(record: dict) -> dict:
    """Return the document the operator keeps."""
    salt = secrets.token_hex(32)
    return {
        "receipt": "AR-" + secrets.token_hex(8).upper(),
        "record": record,
        "salt": salt,
        "alg": ALG,
        "fingerprint": fingerprint(record, salt),
    }


def read_log(path: Path = LOG) -> list[dict]:
    if not path.exists():
        return []
    entries = []
    for number, line in enumerate(path.read_text("utf-8").split("\n"), 1):
        if not line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise LogError(f"line {number}: not valid JSON") from exc
        if not isinstance(entry, dict) or line.encode() != canonical(entry):
            raise LogError(f"line {number}: not in canonical form")
        entries.append(entry)
    return entries


def write_log(entries: list[dict], path: Path = LOG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_bytes(b"".join(canonical(e) + b"\n" for e in entries))
    os.replace(temporary, path)


def _seal(entries: list[dict], body: dict) -> dict:
    entry = {
        "v": FORMAT, "alg": ALG, "seq": len(entries) + 1,
        "prev": entries[-1]["hash"] if entries else GENESIS, **body,
    }
    entry["hash"] = entry_hash(entry)
    entries.append(entry)
    return entry


def append_record(entries: list[dict], receipt: dict) -> dict:
    record = receipt["record"]
    if receipt["fingerprint"] != fingerprint(record, receipt["salt"]):
        raise LogError("the receipt does not match its own fingerprint")
    if find(entries, receipt["receipt"]):
        raise LogError("this receipt is already in the log")
    return _seal(entries, {
        "type": "record",
        "date": record["submitted"][:10],
        "receipt": receipt["receipt"],
        "fingerprint": receipt["fingerprint"],
        **{k: record[k] for k in PUBLIC_FIELDS},
    })


def find(entries: list[dict], receipt: str) -> dict | None:
    for entry in entries:
        if entry["receipt"] == receipt and entry["type"] in ("record", "redacted"):
            return entry
    return None


def amend(entries: list[dict], receipt: str, kind: str, reason: str) -> dict:
    """Add an 'org-verified' or 'redaction' entry about an earlier record."""
    target = find(entries, receipt)
    if target is None:
        raise LogError("no such receipt in the log")
    if target["type"] == "redacted":
        raise LogError("that record is already redacted")
    if kind == "org-verified" and target["operator_type"] != "Organisation":
        raise LogError("that record is not from an organisation")
    reason = clean(reason)
    if not is_safe_text(reason) or len(reason) > 120:
        raise LogError("the reason must be short plain text")
    if kind == "redaction":
        entries[target["seq"] - 1] = {
            **{k: target[k] for k in REDACTED_KEYS}, "type": "redacted",
        }
    return _seal(entries, {
        "type": kind, "date": now().date().isoformat(),
        "receipt": receipt, "reason": reason,
    })


def verify(entries: list[dict]) -> None:
    """Raise LogError unless every entry and every link is intact."""
    prev = GENESIS
    records: dict[str, dict] = {}
    redacted: set[str] = set()
    explained: set[str] = set()
    for seq, entry in enumerate(entries, 1):
        kind = entry.get("type")
        keys = {"record": RECORD_KEYS, "redacted": REDACTED_KEYS}.get(
            kind, AMEND_KEYS)
        if kind not in ("record", "redacted", "redaction", "org-verified"):
            raise LogError(f"entry {seq}: unknown type")
        if set(entry) != keys:
            raise LogError(f"entry {seq}: unexpected or missing fields")
        if entry["v"] != FORMAT or entry["alg"] != ALG or entry["seq"] != seq:
            raise LogError(f"entry {seq}: wrong version, algorithm or number")
        if entry["prev"] != prev:
            raise LogError(f"entry {seq}: the link to the previous entry is broken")
        # A redacted entry keeps its old hash, which can no longer be
        # recomputed. The chain still covers it, and a later entry must say so.
        if kind != "redacted" and entry["hash"] != entry_hash(entry):
            raise LogError(f"entry {seq}: the content was changed")
        receipt = entry["receipt"]
        if kind in ("record", "redacted"):
            if receipt in records:
                raise LogError(f"entry {seq}: duplicate receipt")
            records[receipt] = entry
            if kind == "redacted":
                redacted.add(receipt)
        elif receipt not in records:
            raise LogError(f"entry {seq}: refers to an unknown receipt")
        elif kind == "redaction":
            explained.add(receipt)
        prev = entry["hash"]
    if redacted != explained:
        raise LogError("a record was blanked without a redaction entry, or the reverse")


def head(entries: list[dict]) -> str:
    return entries[-1]["hash"] if entries else GENESIS


def verify_extends(older: list[dict], newer: list[dict]) -> None:
    """Check that `newer` only adds to `older`. Redaction is allowed."""
    verify(older)
    verify(newer)
    if len(newer) < len(older) or any(
            a["hash"] != b["hash"] for a, b in zip(older, newer)):
        raise LogError("the log no longer contains the older copy unchanged")


def read_checkpoints(directory: Path = CHECKPOINTS) -> list[dict]:
    return [json.loads(p.read_text("utf-8"))
            for p in sorted(directory.glob("[0-9]*.json"))
            if not p.name.endswith(".sigstore.json")]


def verify_checkpoints(entries: list[dict], checkpoints: list[dict]) -> None:
    for point in checkpoints:
        size = point["size"]
        if not 0 < size <= len(entries) or entries[size - 1]["hash"] != point["head"]:
            raise LogError(f"the log does not match the checkpoint of size {size}")


def write_checkpoint(entries: list[dict], directory: Path = CHECKPOINTS) -> Path | None:
    """Write a checkpoint if the log grew since the last one."""
    done = read_checkpoints(directory)
    verify_checkpoints(entries, done)
    if not entries or (done and done[-1]["size"] == len(entries)):
        return None
    point = {
        "log": "AI Access License access log", "v": FORMAT, "alg": ALG,
        "size": len(entries), "head": head(entries),
        "time": now().strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    path = directory / f"{len(entries):08d}.json"
    directory.mkdir(exist_ok=True)
    path.write_bytes(canonical(point) + b"\n")
    return path


def cmd_verify(args) -> None:
    entries = read_log()
    verify(entries)
    points = read_checkpoints()
    verify_checkpoints(entries, points)
    if args.previous:
        verify_extends(read_log(Path(args.previous)), entries)
        print("OK: the log still contains your older copy unchanged.")
    kinds = Counter(e["type"] for e in entries)
    print(f"OK: {len(entries)} entries, {kinds['record']} readable records, "
          f"{kinds['redacted']} redacted, {len(points)} checkpoints.")
    print(f"Head: {head(entries)}")


def cmd_check_receipt(args) -> None:
    receipt = json.loads(Path(args.file).read_text("utf-8"))
    entries = read_log()
    verify(entries)
    if receipt["fingerprint"] != fingerprint(receipt["record"], receipt["salt"]):
        raise LogError("the receipt was changed")
    entry = find(entries, receipt["receipt"])
    if entry is None:
        raise LogError("the receipt is not in the log")
    if entry["type"] == "redacted":
        print(f"OK: entry {entry['seq']} exists, but was redacted.")
    elif entry["fingerprint"] != receipt["fingerprint"]:
        raise LogError("the log entry does not match this receipt")
    else:
        print(f"OK: the receipt matches entry {entry['seq']}.")


def cmd_add(args) -> None:
    vault = Path(args.vault).expanduser().resolve()
    if vault == ROOT or ROOT in vault.parents:
        raise LogError("the vault must be outside this public repository")
    data = json.loads(Path(args.file).read_text("utf-8"))
    record = make_record(
        data, load_projects(), data.get("contact", ""), "email",
        now().strftime("%Y-%m-%dT%H:%M:%SZ"))
    receipt = make_receipt(record)
    entries = read_log()
    verify(entries)
    vault.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = vault / f"{receipt['receipt']}.json"
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        json.dump(receipt, handle, indent=2, ensure_ascii=False)
    entry = append_record(entries, receipt)
    write_log(entries)
    print(f"Added entry {entry['seq']}. Send this receipt to the operator: {target}")


def cmd_amend(args) -> None:
    entries = read_log()
    verify(entries)
    amend(entries, args.receipt, args.kind, args.reason)
    verify(entries)
    write_log(entries)
    print(f"Added entry {len(entries)}.")


def cmd_checkpoint(_args) -> None:
    entries = read_log()
    verify(entries)
    path = write_checkpoint(entries)
    print(path.relative_to(ROOT) if path else "")


def cmd_adopt(args) -> None:
    """Fill in the license template for a project."""
    text = (ROOT / "licenses" / "AI-Access-1.0.txt").read_text("utf-8")
    for key, value in {
        "YEAR": args.year or str(now().year), "OWNER": args.owner,
        "RECORD_ADDRESS": args.record_address, "PUBLIC_LOG": args.public_log,
        "CONTACT_ADDRESS": args.contact,
    }.items():
        text = text.replace("{{" + key + "}}", value)
    Path(args.out).write_text(text, "utf-8")
    print(f"Wrote {args.out}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI access log")
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("verify", help="check the whole log")
    p.add_argument("--previous", help="an older copy of entries.jsonl")
    p.set_defaults(run=cmd_verify)
    p = sub.add_parser("check-receipt", help="check a receipt against the log")
    p.add_argument("file")
    p.set_defaults(run=cmd_check_receipt)
    p = sub.add_parser("add", help="log a record received by email (owner)")
    p.add_argument("file")
    p.add_argument("--vault", required=True)
    p.set_defaults(run=cmd_add)
    p = sub.add_parser("redact", help="blank a record's public details (owner)")
    p.add_argument("receipt")
    p.add_argument("--reason", required=True)
    p.set_defaults(run=cmd_amend, kind="redaction")
    p = sub.add_parser("verify-org", help="mark an organisation as checked (owner)")
    p.add_argument("receipt")
    p.add_argument("--reason", default="Confirmed from an address at the organisation's domain")
    p.set_defaults(run=cmd_amend, kind="org-verified")
    p = sub.add_parser("checkpoint", help="write a checkpoint if the log grew")
    p.set_defaults(run=cmd_checkpoint)
    p = sub.add_parser("adopt", help="fill in the license for a project")
    p.add_argument("--owner", required=True)
    p.add_argument("--contact", required=True)
    p.add_argument("--record-address", required=True)
    p.add_argument("--public-log", required=True)
    p.add_argument("--year")
    p.add_argument("--out", default="LICENSE")
    p.set_defaults(run=cmd_adopt)
    args = parser.parse_args(argv)
    try:
        args.run(args)
    except (LogError, OSError, KeyError, ValueError) as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
