import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from generate_workflow import generate
from notify_failure import excerpt, notify, resolve

JOBS = {"jobs": [
    {"id": 1, "name": "detect", "conclusion": "success", "html_url": "https://x/1", "steps": []},
    {"id": 2, "name": "patches", "conclusion": "failure", "html_url": "https://x/2",
     "steps": [{"name": "Set up job", "conclusion": "success"},
               {"name": "Replay patches", "conclusion": "failure"}]},
    {"id": 3, "name": "prepare", "conclusion": "skipped", "html_url": "https://x/3", "steps": []}]}
LOG = ("2026-12-30T12:02:50.7673480Z error: patch failed: browser/a.cc:16\n"
       "2026-12-30T12:02:50.7673480Z Applying: something\n")


class FakeGh:
    def __init__(self, issues=(), log=LOG, delayed=0):
        self.issues, self.log, self.delayed, self.calls = issues, log, delayed, []

    def __call__(self, *args, stdin=None):
        self.calls.append((args, stdin))
        if args[0] == "api":
            if args[1].endswith("/logs"):
                if self.log is None or self.delayed:
                    self.delayed = max(0, self.delayed - 1)
                    raise subprocess.CalledProcessError(1, "gh")
                return self.log
            return json.dumps(JOBS)
        if args[:2] == ("issue", "list"):
            return json.dumps([{"number": number} for number in self.issues])
        return ""

    def sent(self, *command):
        return [call for call in self.calls if call[0][:len(command)] == command]


class NotifyTests(unittest.TestCase):
    def run_with(self, fake, action, *args):
        with patch("notify_failure.gh", fake), patch("notify_failure.time.sleep"):
            action("owner/repo", "99", *args)

    def test_first_failure_opens_assigned_issue_with_cause(self):
        fake = FakeGh()
        self.run_with(fake, notify, "v1.2.3")
        (args, body), = fake.sent("issue", "create")
        self.assertEqual(args[args.index("--assignee") + 1], "owner")
        self.assertIn("v1.2.3", args[args.index("--title") + 1])
        for text in ["@owner", "actions/runs/99", "patches", "Replay patches", "patch failed: browser/a.cc:16"]:
            self.assertIn(text, body)
        self.assertNotIn("Applying", body)
        self.assertNotIn("detect", body)

    def test_repeated_failure_comments_instead_of_opening_another_issue(self):
        fake = FakeGh(issues=[7])
        self.run_with(fake, notify, "v1.2.3")
        self.assertEqual(len(fake.sent("issue", "comment", 7)), 1)
        self.assertEqual(fake.sent("issue", "create"), [])

    def test_missing_log_or_version_still_notifies(self):
        fake = FakeGh(log=None)
        self.run_with(fake, notify, "")
        self.assertEqual(len(fake.sent("issue", "create")), 1)

    def test_log_published_late_is_still_included(self):
        fake = FakeGh(delayed=2)
        self.run_with(fake, notify, "v1.2.3")
        self.assertIn("patch failed: browser/a.cc:16", fake.sent("issue", "create")[0][1])

    def test_success_closes_open_report_only(self):
        fake = FakeGh(issues=[7])
        self.run_with(fake, resolve)
        self.assertEqual(len(fake.sent("issue", "close", 7)), 1)
        fake = FakeGh()
        self.run_with(fake, resolve)
        self.assertEqual(fake.sent("issue", "close"), [])

    def test_excerpt_is_bounded(self):
        self.assertEqual(len(excerpt("error: x\n" * 500).splitlines()), 15)

    def test_every_job_is_watched(self):
        jobs = generate().split("\njobs:\n", 1)[1]
        names = [line.strip()[:-1] for line in jobs.splitlines()
                 if line.startswith("  ") and not line.startswith("   ") and line.endswith(":")]
        notify_job = jobs.split("\n  notify:\n", 1)[1]
        needs = notify_job.split("needs: [", 1)[1].split("]", 1)[0].split(", ")
        self.assertEqual(sorted(needs), sorted(set(names) - {"notify"}))


if __name__ == "__main__":
    unittest.main()
