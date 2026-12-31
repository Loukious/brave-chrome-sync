"""Report failed browser builds through one GitHub issue, closed by the next success.

Scheduled builds are dispatched by github-actions[bot], so GitHub does not email
the repository owner about their failures. Issue activity does notify the owner.
"""
import argparse
import json
import os
import re
import subprocess
import time

LABEL = "build-failure"
FAILED = ("failure", "timed_out", "cancelled")
INTERESTING = re.compile(r"error:|FAILED:|patch failed|failed patches|Error: |##\[error\]", re.IGNORECASE)
TIMESTAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def gh(*args, stdin=None):
    return subprocess.run(["gh", *map(str, args)], input=stdin, check=True, text=True,
                          capture_output=True, encoding="utf-8", errors="replace").stdout


def failed_jobs(repository, run_id):
    jobs = json.loads(gh("api", f"repos/{repository}/actions/runs/{run_id}/jobs?per_page=100"))["jobs"]
    return [job for job in jobs if job["conclusion"] in FAILED]


def excerpt(log, limit=15):
    lines = [ANSI.sub("", TIMESTAMP.sub("", line)).rstrip()[:300] for line in log.splitlines()]
    return "\n".join([line for line in lines if INTERESTING.search(line)][:limit])


def job_errors(repository, job, attempts=3, delay=10):
    # Logs can take a while to appear after a job ends, and a lost runner may
    # leave none at all. Still send the notification without them.
    for attempt in range(1, attempts + 1):
        try:
            # gh refuses to print colored logs without this flag; excerpt() strips the colors.
            return excerpt(gh("api", f"repos/{repository}/actions/jobs/{job['id']}/logs",
                              "--allow-escape-sequences"))
        except subprocess.CalledProcessError as error:
            print(f"Log of {job['name']} is unavailable (attempt {attempt}/{attempts}): "
                  f"{(error.stderr or '').strip()[:300]}", flush=True)
            if attempt < attempts:
                time.sleep(delay)
    return ""


def report(repository, run_id, tag, jobs):
    owner = repository.split("/")[0]
    url = f"https://github.com/{repository}/actions/runs/{run_id}"
    parts = [f"@{owner} the browser build for **{tag or 'an unresolved Brave version'}** failed: {url}"]
    for job in jobs:
        steps = [step["name"] for step in job.get("steps", []) if step["conclusion"] in FAILED]
        parts.append(f"### [{job['name']}]({job['html_url']})\n"
                     f"Failed step: {', '.join(steps) or 'unknown (the runner may have been lost)'}")
        if errors := job_errors(repository, job):
            parts.append(f"~~~~text\n{errors}\n~~~~")
    return "\n\n".join(parts) + "\n"


def open_issues(repository):
    return [issue["number"] for issue in json.loads(gh(
        "issue", "list", "--repo", repository, "--label", LABEL, "--state", "open", "--json", "number"))]


def notify(repository, run_id, tag):
    body = report(repository, run_id, tag, failed_jobs(repository, run_id))
    if issues := open_issues(repository):
        gh("issue", "comment", issues[0], "--repo", repository, "--body-file", "-", stdin=body)
        print(f"Updated build failure issue #{issues[0]}", flush=True)
        return
    gh("label", "create", LABEL, "--repo", repository, "--force", "--color", "d73a4a",
       "--description", "Automatic browser build failure report")
    print(gh("issue", "create", "--repo", repository, "--label", LABEL,
             "--assignee", repository.split("/")[0], "--title", f"Browser build failed: {tag or 'unknown version'}",
             "--body-file", "-", stdin=body).strip(), flush=True)


def resolve(repository, run_id):
    for number in open_issues(repository):
        gh("issue", "close", number, "--repo", repository, "--comment",
           f"Builds are working again: https://github.com/{repository}/actions/runs/{run_id}")
        print(f"Closed build failure issue #{number}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--status", choices=["failed", "passed"], required=True)
    parser.add_argument("--tag", default="")
    args = parser.parse_args()
    repository, run_id = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_RUN_ID"]
    if args.status == "failed":
        notify(repository, run_id, args.tag)
    else:
        resolve(repository, run_id)


if __name__ == "__main__":
    main()
