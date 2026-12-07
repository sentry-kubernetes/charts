import json
import os
import subprocess
import time


BASE = "develop"
APPROVER_ID = 5103928  # Mokto
LABEL = "automerge"
WORKFLOWS = ("conventional-commits-check.yaml", "lint-test.yaml")


def api(path, *, paginate=False, method="GET", env=None, **fields):
    cmd = ["gh", "api", "--method", method, f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"]
    if paginate:
        cmd.extend(["--paginate", "--slurp", "-F", "per_page=100"])
    for key, value in fields.items():
        cmd.extend(["-f", f"{key}={value}"])
    return json.loads(subprocess.check_output(cmd, text=True, env=env))


def eligible(pr):
    return (
        pr["state"] == "open"
        and pr["base"]["ref"] == BASE
        and not pr["draft"]
        and pr["mergeable"] is not False
        and any(label["name"] == LABEL for label in pr["labels"])
    )


def current_approval(reviews, sha):
    decision = next(
        (review for review in reversed(reviews)
         if review["user"] and review["user"]["id"] == APPROVER_ID
         and review["state"] in {"APPROVED", "CHANGES_REQUESTED", "DISMISSED"}),
        None,
    )
    return decision is not None and decision["state"] == "APPROVED" and decision["commit_id"] == sha


def green(runs, number):
    latest = max(
        (run for run in runs if run["display_title"] == f"{BASE} PR #{number}"),
        key=lambda run: (run["created_at"], run["id"]),
        default=None,
    )
    return latest is not None and latest["status"] == "completed" and latest["conclusion"] == "success"


def automerge(merge_env):
    pages = api("issues", paginate=True, state="open", labels=LABEL)
    for issue in (item for page in pages for item in page if "pull_request" in item):
        number = issue["number"]
        path = f"pulls/{number}"
        pr = api(path)
        if not eligible(pr):
            continue
        sha = pr["head"]["sha"]
        for workflow in WORKFLOWS:
            pages = api(f"actions/workflows/{workflow}/runs", paginate=True, head_sha=sha, event="pull_request")
            if not green((run for page in pages for run in page["workflow_runs"]), number):
                break
        else:
            reviews = api(f"{path}/reviews", paginate=True)
            if not current_approval([review for page in reviews for review in page], sha):
                continue
            pr = api(path)
            if pr["mergeable"] is None:
                # GitHub computes mergeability asynchronously after the first read.
                time.sleep(2)
                pr = api(path)
            if not eligible(pr) or pr["mergeable"] is not True or pr["head"]["sha"] != sha:
                continue
            result = api(f"{path}/merge", method="PUT", env=merge_env, sha=sha, merge_method="squash")
            if not result["merged"]:
                raise RuntimeError(f"PR #{number}: {result['message']}")
            print(f"Squash-merged PR #{number} at {sha}", flush=True)


if __name__ == "__main__":
    token = os.environ.pop("MERGE_TOKEN")
    if not token:
        raise SystemExit("PERSONAL_TOKEN is required to trigger the release workflow on merge")
    automerge({**os.environ, "GH_TOKEN": token})
