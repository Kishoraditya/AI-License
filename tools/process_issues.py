#!/usr/bin/env python3
"""Turn open access-record issues into log entries. Runs in GitHub Actions.

Every run handles all waiting issues, so a cancelled or failed run loses
nothing. Issue text comes from strangers: it is only ever parsed and
validated, never executed, printed to the workflow log or given to an AI.

    process_issues.py append     validate, comment, add entries to the log file
    process_issues.py finalize   after the push: confirm, label and close

A bot comment holds the receipt. It is posted before the push, so a run that
stops half-way is picked up later with the same receipt.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys

import ailog

TITLE = "[AI access]"
MARKER = "<!-- ai-access-log:v1 -->"
BOT = "github-actions[bot]"
LABEL = "access-record"
DONE = "recorded"
FIX = "needs-fix"
REVIEW = "needs-review"
MAX_PER_DAY = 10

HEADINGS = {
    "Project": "project",
    "Part of the work": "material",
    "AI system": "ai_system",
    "AI provider": "provider",
    "Model and version": "model",
    "Purpose": "use",
    "Who is the operator?": "operator_type",
    "Organisation's legal name": "organisation",
    "Acceptance": "accepted",
}


class Api:
    """The few GitHub calls this script needs, through the gh CLI."""

    def __init__(self, repo: str):
        self.repo = repo

    def call(self, method: str, path: str, body: dict | None = None):
        command = ["gh", "api", "-X", method, f"repos/{self.repo}/{path}"]
        if body is not None:
            command += ["--input", "-"]
        done = subprocess.run(
            command, input=None if body is None else json.dumps(body),
            capture_output=True, text=True, check=False)
        if done.returncode:
            raise RuntimeError(f"GitHub API call failed: {method} {path.split('?')[0]}")
        return json.loads(done.stdout) if done.stdout.strip() else None

    def pages(self, path: str) -> list:
        items, page = [], 1
        joiner = "&" if "?" in path else "?"
        while True:
            batch = self.call("GET", f"{path}{joiner}per_page=100&page={page}")
            items += batch
            if len(batch) < 100:
                return items
            page += 1


def parse_body(body: str) -> tuple[dict, list[str]]:
    """Read either the issue form's headings or one ```json block."""
    body = (body or "").replace("\r\n", "\n")
    block = re.search(r"```json\n(.*?)\n```", body, re.DOTALL)
    if block:
        try:
            data = json.loads(block.group(1))
        except json.JSONDecodeError:
            return {}, ["The JSON block could not be read."]
        if not isinstance(data, dict):
            return {}, ["The JSON block must be one object."]
        unknown = set(data) - set(HEADINGS.values())
        if unknown:
            return {}, ["The JSON block has fields that are not in the format."]
        return data, []
    fields: dict = {}
    for part in re.split(r"^### ", body, flags=re.MULTILINE)[1:]:
        heading, _, value = part.partition("\n")
        name = HEADINGS.get(heading.strip())
        if name is None:
            continue
        if name in fields:
            return {}, ["A section appears more than once."]
        value = value.strip()
        if name == "accepted":
            fields[name] = bool(re.match(r"- \[[xX]\] ", value))
        else:
            fields[name] = "" if value == "_No response_" else value
    if not fields:
        return {}, ["No access record was found. Please use the form."]
    return fields, []


def is_candidate(issue: dict) -> bool:
    labels = {label["name"] for label in issue["labels"]}
    return ("pull_request" not in issue
            and (LABEL in labels or issue["title"].startswith(TITLE))
            and DONE not in labels and REVIEW not in labels)


def receipt_comment(receipt: dict, entry: dict | None, repo: str) -> str:
    status = (
        f"**Recorded as entry {entry['seq']}.** AI use described below is covered "
        "for 12 months from the submission date."
        if entry else "**Received.** The log entry is being published."
    )
    text = json.dumps(receipt, indent=2, ensure_ascii=False)
    return (
        f"{MARKER}\n{status}\n\nReceipt: `{receipt['receipt']}`\n\n"
        f"Keep a copy of this receipt. It proves the record even if this page "
        f"goes away.\n\n```json\n{text}\n```\n\n"
        f"To have your details removed, see [the privacy notice]"
        f"(https://github.com/{repo}/blob/main/docs/PRIVACY.md)."
    )


def problem_comment(problems: list[str]) -> str:
    lines = "\n".join(f"- {p}" for p in problems)
    return (f"{MARKER}\n**Not recorded yet.** Please edit the issue to fix this:"
            f"\n\n{lines}\n\nIt is checked again after each edit.")


def bot_comment(api: Api, number: int) -> dict | None:
    for comment in api.pages(f"issues/{number}/comments"):
        if comment["user"]["login"] == BOT and comment["body"].startswith(MARKER):
            return comment
    return None


def saved_receipt(comment: dict | None) -> dict | None:
    if comment is None:
        return None
    block = re.search(r"```json\n(.*?)\n```", comment["body"].replace("\r\n", "\n"), re.DOTALL)
    return json.loads(block.group(1)) if block else None


def upsert(api: Api, number: int, comment: dict | None, body: str) -> None:
    if comment is None:
        api.call("POST", f"issues/{number}/comments", {"body": body})
    elif comment["body"].replace("\r\n", "\n") != body:
        api.call("PATCH", f"issues/comments/{comment['id']}", {"body": body})


def filed_last_day(api: Api, issue: dict) -> int:
    """Count the author's access records in the 24 hours before this one."""
    end = dt.datetime.fromisoformat(issue["created_at"])
    since = (end - dt.timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    author = issue["user"]["login"]
    found = api.pages(f"issues?state=all&creator={author}&since={since}")
    return sum(
        1 for other in found
        if other["title"].startswith(TITLE) and other["number"] < issue["number"]
        and end - dt.datetime.fromisoformat(other["created_at"]) < dt.timedelta(days=1))


def append(api: Api) -> int:
    projects = ailog.load_projects()
    entries = ailog.read_log()
    ailog.verify(entries)
    issues = sorted(api.pages("issues?state=open"), key=lambda i: i["number"])
    for issue in filter(is_candidate, issues):
        number = issue["number"]
        comment = bot_comment(api, number)
        receipt = saved_receipt(comment)
        if receipt is None:
            if filed_last_day(api, issue) >= MAX_PER_DAY:
                api.call("POST", f"issues/{number}/labels", {"labels": [REVIEW]})
                continue
            fields, problems = parse_body(issue["body"])
            if not problems:
                _, problems = ailog.validate_fields(fields, projects)
            if problems:
                upsert(api, number, comment, problem_comment(problems))
                api.call("POST", f"issues/{number}/labels", {"labels": [FIX]})
                continue
            record = ailog.make_record(
                fields, projects, f"github:{issue['user']['login']}",
                "github-account", issue["created_at"])
            receipt = ailog.make_receipt(record)
            upsert(api, number, comment, receipt_comment(receipt, None, api.repo))
        if ailog.find(entries, receipt["receipt"]) is None:
            ailog.append_record(entries, receipt)
    ailog.verify(entries)
    ailog.write_log(entries)
    print(f"The log has {len(entries)} entries.")
    return 0


def finalize(api: Api) -> int:
    entries = ailog.read_log()
    for issue in filter(is_candidate, api.pages("issues?state=open")):
        number = issue["number"]
        comment = bot_comment(api, number)
        receipt = saved_receipt(comment)
        entry = receipt and ailog.find(entries, receipt["receipt"])
        if not entry:
            continue
        upsert(api, number, comment, receipt_comment(receipt, entry, api.repo))
        if FIX in {label["name"] for label in issue["labels"]}:
            api.call("DELETE", f"issues/{number}/labels/{FIX}")
        api.call("POST", f"issues/{number}/labels", {"labels": [LABEL, DONE]})
        api.call("PATCH", f"issues/{number}",
                 {"state": "closed", "state_reason": "completed"})
    return 0


if __name__ == "__main__":
    client = Api(os.environ["GITHUB_REPOSITORY"])
    sys.exit({"append": append, "finalize": finalize}[sys.argv[1]](client))
