"""Run with: python -m unittest discover -s tests"""
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ailog  # noqa: E402
import process_issues as pi  # noqa: E402

PROJECTS = ailog.load_projects()
FIELDS = {
    "project": "demo", "material": "All files", "ai_system": "Example Agent",
    "provider": "Example Co", "model": "ex-1", "use": "Coding assistance",
    "operator_type": "Individual", "organisation": "", "accepted": True,
}
FORM = """### Project

demo

### Part of the work

All files

### AI system

Example Agent

### AI provider

Example Co

### Model and version

_No response_

### Purpose

Training or fine-tuning

### Who is the operator?

Organisation

### Organisation's legal name

Acme & Sons (India) Pvt. Ltd.

### Acceptance

- [x] I accept"""


def receipt(**changes):
    record = ailog.make_record({**FIELDS, **changes}, PROJECTS,
                               "github:someone", "github-account",
                               "2026-12-27T10:00:00Z")
    return ailog.make_receipt(record)


def sample(count=3):
    entries = []
    for _ in range(count):
        ailog.append_record(entries, receipt())
    return entries


class LogTests(unittest.TestCase):
    def test_good_chain(self):
        ailog.verify(sample())
        ailog.verify([])

    def test_edit_is_caught_even_if_rehashed(self):
        entries = sample()
        entries[1]["use"] = "Research"
        with self.assertRaises(ailog.LogError):
            ailog.verify(entries)
        entries[1]["hash"] = ailog.entry_hash(entries[1])
        with self.assertRaises(ailog.LogError):
            ailog.verify(entries)

    def test_delete_and_reorder_are_caught(self):
        entries = sample()
        for bad in (entries[1:], [entries[0], entries[2]], entries[::-1]):
            with self.assertRaises(ailog.LogError):
                ailog.verify(bad)

    def test_full_rewrite_is_caught_by_checkpoint_and_old_copy(self):
        old = sample()
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNotNone(ailog.write_checkpoint(old, Path(folder)))
            self.assertIsNone(ailog.write_checkpoint(old, Path(folder)))
            points = ailog.read_checkpoints(Path(folder))
        rewritten = sample(4)
        ailog.verify(rewritten)
        with self.assertRaises(ailog.LogError):
            ailog.verify_checkpoints(rewritten, points)
        with self.assertRaises(ailog.LogError):
            ailog.verify_checkpoints(old[:2], points)
        with self.assertRaises(ailog.LogError):
            ailog.verify_extends(old, rewritten)

    def test_redaction(self):
        entries = sample()
        before = copy.deepcopy(entries)
        target = entries[1]["receipt"]
        ailog.amend(entries, target, "redaction", "Erasure request")
        ailog.verify(entries)
        ailog.verify_extends(before, entries)
        self.assertNotIn("fingerprint", entries[1])
        self.assertNotIn("ai_system", entries[1])
        with self.assertRaises(ailog.LogError):
            ailog.verify(entries[:-1])

    def test_silent_blanking_is_caught(self):
        entries = sample()
        entries[1] = {**{k: entries[1][k] for k in ailog.REDACTED_KEYS},
                      "type": "redacted"}
        with self.assertRaises(ailog.LogError):
            ailog.verify(entries)

    def test_org_verification(self):
        entries = []
        ailog.append_record(entries, receipt())
        r = receipt(operator_type="Organisation", organisation="Acme Ltd")
        ailog.append_record(entries, r)
        with self.assertRaises(ailog.LogError):
            ailog.amend(entries, entries[0]["receipt"], "org-verified", "ok")
        ailog.amend(entries, r["receipt"], "org-verified", "Domain checked")
        ailog.verify(entries)

    def test_operator_reference_never_reaches_the_log(self):
        self.assertNotIn("someone", json.dumps(sample()))

    def test_receipt_fingerprint(self):
        r = receipt()
        r["record"]["material"] = "Other"
        with self.assertRaises(ailog.LogError):
            ailog.append_record([], r)

    def test_round_trip_with_unicode(self):
        entries = []
        ailog.append_record(entries, receipt(material="दस्तावेज़ और कोड"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "log.jsonl"
            ailog.write_log(entries, path)
            self.assertEqual(ailog.read_log(path), entries)


class ValidationTests(unittest.TestCase):
    def test_hostile_text_is_refused(self):
        for bad in ("<script>", "a\nb", "`x`", "$(id)", "[a](b)", "@someone",
                    "a|b", "https://x.test", "x" * 121, "a\u202eb"):
            with self.subTest(bad=bad):
                _, problems = ailog.validate_fields({**FIELDS, "material": bad}, PROJECTS)
                self.assertTrue(problems)

    def test_required_choices(self):
        for change in ({"accepted": False}, {"accepted": "true"}, {"use": "Fun"},
                       {"project": "nope"}, {"operator_type": "Organisation"},
                       {"organisation": "Acme"}, {"provider": ""}):
            with self.subTest(change=change):
                _, problems = ailog.validate_fields({**FIELDS, **change}, PROJECTS)
                self.assertTrue(problems)

    def test_several_purposes(self):
        for value in ("Research, Coding assistance", ["Research", "Coding assistance"]):
            out, problems = ailog.validate_fields({**FIELDS, "use": value}, PROJECTS)
            self.assertEqual((out["use"], problems), ("Coding assistance, Research", []))
        _, problems = ailog.validate_fields({**FIELDS, "use": "Research, Fun"}, PROJECTS)
        self.assertTrue(problems)

    def test_every_logged_license_text_is_kept(self):
        kept = {hashlib.sha256(p.read_bytes()).hexdigest()
                for p in (ROOT / "licenses").glob("*.txt")}
        for entry in ailog.read_log():
            if entry["type"] == "record":
                self.assertIn(entry["license_sha256"], kept)

    def test_demo_uses_the_current_terms(self):
        current = (ROOT / "licenses/AI-Access-1.0.txt").read_text("utf-8")
        demo = (ROOT / "examples/demo/LICENSE").read_text("utf-8")
        self.assertEqual(demo.split("\n")[7:], current.split("\n")[7:])

    def test_registry_matches_license_text(self):
        for project in PROJECTS.values():
            name = project["license"].removeprefix("LicenseRef-") + ".txt"
            text = (ROOT / "licenses" / name).read_bytes()
            self.assertEqual(project["license_sha256"], hashlib.sha256(text).hexdigest())

    def test_form_and_script_agree(self):
        form = (ROOT / ".github/ISSUE_TEMPLATE/access-record.yml").read_text("utf-8")
        for heading in pi.HEADINGS:
            self.assertIn(f"label: {heading}\n", form)
        for option in (*ailog.USES, *PROJECTS):
            self.assertIn(f"- {option}\n", form)


class FakeApi:
    """An in-memory GitHub with just enough behaviour for the script."""
    repo = "o/r"

    def __init__(self):
        self.issues, self.comments = [], {}

    def file(self, body, title="[AI access] demo", user="someone"):
        n = len(self.issues) + 1
        self.issues.append({"number": n, "title": title, "body": body, "labels": [],
                            "state": "open", "user": {"login": user},
                            "created_at": "2026-12-27T10:00:00Z"})
        self.comments[n] = []
        return n

    def pages(self, path):
        if "/comments" in path:
            return self.comments[int(path.split("/")[1])]
        if "state=all" in path:
            who = path.split("creator=")[1].split("&")[0]
            return [i for i in self.issues if i["user"]["login"] == who]
        return [i for i in self.issues if i["state"] == "open"]

    def call(self, method, path, body=None):
        parts = path.split("/")
        if parts[1] == "comments":
            for comment in sum(self.comments.values(), []):
                if comment["id"] == int(parts[2]):
                    comment["body"] = body["body"]
            return
        issue = self.issues[int(parts[1]) - 1]
        if parts[-1] == "comments":
            self.comments[issue["number"]].append(
                {"id": sum(map(len, self.comments.values())) + 1,
                 "user": {"login": pi.BOT}, "body": body["body"]})
        elif method == "DELETE":
            issue["labels"] = [x for x in issue["labels"] if x["name"] != parts[-1]]
        elif parts[-1] == "labels":
            issue["labels"] += [{"name": x} for x in body["labels"]]
        else:
            issue["state"] = body["state"]


class IssueTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        path = Path(self.folder.name) / "log.jsonl"
        for name in ("read_log", "write_log"):
            original = getattr(ailog, name)
            self.addCleanup(setattr, ailog, name, original)
        read, write = ailog.read_log, ailog.write_log
        ailog.read_log = lambda: read(path)
        ailog.write_log = lambda entries: write(entries, path)
        self.path, self.api = path, FakeApi()

    def labels(self, n):
        return {x["name"] for x in self.api.issues[n - 1]["labels"]}

    def test_form_to_closed_issue(self):
        n = self.api.file(FORM)
        pi.append(self.api)
        self.assertEqual(self.api.issues[0]["state"], "open")
        pi.finalize(self.api)
        entry, = ailog.read_log()
        self.assertEqual(entry["organisation"], "Acme & Sons (India) Pvt. Ltd.")
        self.assertEqual(entry["model"], "Not known")
        self.assertEqual(self.api.issues[0]["state"], "closed")
        self.assertIn(pi.DONE, self.labels(n))
        self.assertIn("entry 1", self.api.comments[n][0]["body"])
        self.assertEqual(len(self.api.comments[n]), 1)

    def test_json_body(self):
        self.api.file("```json\n" + json.dumps(FIELDS) + "\n```")
        pi.append(self.api)
        self.assertEqual(len(ailog.read_log()), 1)

    def test_lost_push_reuses_the_receipt(self):
        self.api.file(FORM)
        pi.append(self.api)
        first, = ailog.read_log()
        self.path.unlink()
        pi.append(self.api)
        pi.append(self.api)
        again, = ailog.read_log()
        self.assertEqual(first["fingerprint"], again["fingerprint"])

    def test_problem_then_fix(self):
        n = self.api.file(FORM.replace("[x]", "[ ]"))
        pi.append(self.api)
        pi.finalize(self.api)
        self.assertEqual(self.labels(n), {pi.FIX})
        self.api.issues[0]["body"] = FORM
        pi.append(self.api)
        pi.finalize(self.api)
        self.assertEqual(self.labels(n), {pi.LABEL, pi.DONE})

    def test_fake_bot_comment_is_ignored(self):
        n = self.api.file(FORM)
        fake = pi.receipt_comment(receipt(material="Forged"), None, "o/r")
        self.api.comments[n].append({"id": 99, "user": {"login": "someone"}, "body": fake})
        pi.append(self.api)
        self.assertEqual(ailog.read_log()[0]["material"], "All files")

    def test_rate_limit_and_unrelated_issues(self):
        self.api.file("Hello", title="A question")
        for _ in range(pi.MAX_PER_DAY + 2):
            self.api.file(FORM)
        pi.append(self.api)
        self.assertEqual(len(ailog.read_log()), pi.MAX_PER_DAY)
        self.assertIn(pi.REVIEW, self.labels(pi.MAX_PER_DAY + 3))

    def test_repeated_section(self):
        _, problems = pi.parse_body(FORM + "\n\n### Project\n\nother")
        self.assertTrue(problems)


if __name__ == "__main__":
    unittest.main()
