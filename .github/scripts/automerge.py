import base64
import json
import os
import re
import subprocess
import time


BASE = "develop"
APPROVER_ID = 5103928  # Mokto
LABEL = "automerge"
RELEASE_LABEL = "autorelease: pending"
MANIFEST = ".release-please-manifest.json"
VERSION = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
WORKFLOWS = ("conventional-commits-check.yaml", "lint-test.yaml")


def api(path, *, paginate=False, method="GET", env=None, **fields):
    cmd = ["gh", "api", "--method", method, f"repos/{os.environ['GITHUB_REPOSITORY']}/{path}"]
    if paginate:
        cmd.extend(["--paginate", "--slurp", "-F", "per_page=100"])
    for key, value in fields.items():
        cmd.extend(["-f", f"{key}={value}"])
    return json.loads(subprocess.check_output(cmd, text=True, env=env))


def eligible(pr, label):
    return (
        pr["state"] == "open"
        and pr["base"]["ref"] == BASE
        and not pr["draft"]
        and pr["mergeable"] is not False
        and any(item["name"] == label for item in pr["labels"])
        and (label != RELEASE_LABEL or (
            pr["head"]["ref"] == f"release-please--branches--{BASE}"
            and pr["head"]["repo"] is not None
            and pr["head"]["repo"]["id"] == pr["base"]["repo"]["id"]
        ))
    )


def non_major_release(before, after, files):
    if before.keys() != after.keys():
        return False
    expected = {MANIFEST}
    for chart, old in before.items():
        new = after[chart]
        if old == new:
            continue
        old_version = VERSION.fullmatch(old)
        new_version = VERSION.fullmatch(new)
        if not old_version or not new_version:
            return False
        old_parts, new_parts = (tuple(map(int, version.groups())) for version in (old_version, new_version))
        if old_parts[0] != new_parts[0] or new_parts <= old_parts:
            return False
        chart_file = f"{chart}/Chart.yaml"
        patch = files.get(chart_file, {}).get("patch", "")
        changed = [line for line in patch.splitlines() if line.startswith(("+", "-"))]
        if changed != [f"-version: {old}", f"+version: {new}"]:
            return False
        expected.update((chart_file, f"{chart}/CHANGELOG.md"))
    return len(expected) > 1 and files.keys() == expected and all(file["status"] == "modified" for file in files.values())


def release_ready(path, sha):
    before, after = (
        json.loads(base64.b64decode(api(f"contents/{MANIFEST}", ref=ref)["content"]))
        for ref in (BASE, sha)
    )
    pages = api(f"{path}/files", paginate=True)
    files = {file["filename"]: file for page in pages for file in page}
    return non_major_release(before, after, files)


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


def automerge(merge_env, *, release=False):
    label = RELEASE_LABEL if release else LABEL
    pages = api("issues", paginate=True, state="open", labels=label)
    for issue in (item for page in pages for item in page if "pull_request" in item):
        number = issue["number"]
        path = f"pulls/{number}"
        pr = api(path)
        if not eligible(pr, label):
            continue
        sha = pr["head"]["sha"]
        for workflow in WORKFLOWS:
            pages = api(f"actions/workflows/{workflow}/runs", paginate=True, head_sha=sha, event="pull_request")
            if not green((run for page in pages for run in page["workflow_runs"]), number):
                break
        else:
            if release:
                if not release_ready(path, sha):
                    print(f"Skipping PR #{number}: not a metadata-only patch or minor chart release", flush=True)
                    continue
            else:
                reviews = api(f"{path}/reviews", paginate=True)
                if not current_approval([review for page in reviews for review in page], sha):
                    continue
            pr = api(path)
            if pr["mergeable"] is None:
                # GitHub computes mergeability asynchronously after the first read.
                time.sleep(2)
                pr = api(path)
            if not eligible(pr, label) or pr["mergeable"] is not True or pr["head"]["sha"] != sha:
                continue
            for attempt in range(3):
                try:
                    result = api(f"{path}/merge", method="PUT", env=merge_env, sha=sha, merge_method="squash")
                    break
                except subprocess.CalledProcessError:
                    # A failed response can still have merged the PR
                    if api(path)["merged"]:
                        result = {"merged": True}
                        break
                    if attempt == 2:
                        raise
                    time.sleep(30)
            if not result["merged"]:
                raise RuntimeError(f"PR #{number}: {result['message']}")
            print(f"Squash-merged PR #{number} at {sha}", flush=True)


if __name__ == "__main__":
    token = os.environ.pop("MERGE_TOKEN")
    if not token:
        raise SystemExit("PERSONAL_TOKEN is required to trigger the release workflow on merge")
    automerge({**os.environ, "GH_TOKEN": token}, release=os.environ.get("GITHUB_EVENT_NAME") == "schedule")
