import base64
import json
import subprocess
from unittest.mock import patch

import automerge


PR = {
    "state": "open", "base": {"ref": "develop"}, "draft": False, "mergeable": True, "merged": False,
    "labels": [{"name": "automerge"}], "head": {"sha": "current"},
}
RELEASE_PR = {
    **PR, "labels": [{"name": "autorelease: pending"}],
    "base": {"ref": "develop", "repo": {"id": 1}},
    "head": {"sha": "current", "ref": "release-please--branches--develop", "repo": {"id": 1}},
}
BEFORE = {"charts/sentry": "37.0.0", "charts/sentry-kubernetes": "0.4.0"}
PATCH = {**BEFORE, "charts/sentry": "37.0.1"}
REVIEW = {"user": {"id": 5103928}, "state": "APPROVED", "commit_id": "current"}
RUN = {"id": 1, "created_at": "2026-01-01", "display_title": "develop PR #42",
       "status": "completed", "conclusion": "success"}


def release_files(after):
    yield {"filename": automerge.MANIFEST, "status": "modified"}
    for chart, old in BEFORE.items():
        if chart in after and old != after[chart]:
            yield {"filename": f"{chart}/Chart.yaml", "status": "modified",
                   "patch": f"@@ -2,5 +2,5 @@\n-version: {old}\n+version: {after[chart]}"}
            yield {"filename": f"{chart}/CHANGELOG.md", "status": "modified"}


def merges(*, pr=PR, reviews=(REVIEW,), runs=None, refreshed=None, release=False, after=PATCH, files=None,
           failures=0, merged_on_failure=False):
    seen = []
    if runs is None:
        runs = {workflow: [RUN] for workflow in automerge.WORKFLOWS}

    def api(path, **request):
        if path == "issues":
            assert request["labels"] == ("autorelease: pending" if release else "automerge")
            return [[{"number": 41}, {"number": 42, "pull_request": {}}]]
        if path == "pulls/42":
            if merged_on_failure and "failed" in seen:
                return {**pr, "merged": True}
            response = refreshed if seen and refreshed is not None else pr
            seen.append(path)
            return response
        if path == "pulls/42/reviews":
            assert not release
            return [[review] for review in reviews]
        if path == f"contents/{automerge.MANIFEST}":
            versions = {"develop": BEFORE, "current": after}[request["ref"]]
            return {"content": base64.b64encode(json.dumps(versions).encode()).decode()}
        if path == "pulls/42/files":
            return [list(release_files(after)) if files is None else files]
        if path.startswith("actions/workflows/"):
            assert request["head_sha"] == "current" and request["event"] == "pull_request"
            return [{"workflow_runs": runs[path.split("/")[2]]}]
        assert path == "pulls/42/merge", path
        assert request == {"method": "PUT", "env": {"GH_TOKEN": "merge"},
                           "sha": "current", "merge_method": "squash"}
        seen.append(path)
        if seen.count(path) <= failures:
            seen.append("failed")
            raise subprocess.CalledProcessError(1, "gh")
        return {"merged": True}

    with patch.object(automerge, "api", api), patch.object(automerge.time, "sleep"):
        automerge.automerge({"GH_TOKEN": "merge"}, release=release)
    return seen.count("pulls/42/merge")


assert merges(reviews=[REVIEW, {**REVIEW, "state": "COMMENTED"}])
for patch_values in ({"labels": []}, {"draft": True}, {"base": {"ref": "other"}}, {"mergeable": False}):
    assert not merges(pr={**PR, **patch_values})
assert not merges(reviews=[{**REVIEW, "user": {"id": 1}}])
for patch_values in ({"commit_id": "old"}, {"state": "DISMISSED"}, {"state": "CHANGES_REQUESTED"}):
    assert not merges(reviews=[REVIEW, {**REVIEW, **patch_values}])
assert not merges(refreshed={**PR, "head": {"sha": "new"}})
assert not merges(refreshed={**PR, "labels": []})
assert merges(pr={**PR, "mergeable": None}, refreshed=PR)
assert not merges(refreshed={**PR, "mergeable": None})
for patch_values in ({"status": "in_progress"}, {"conclusion": "failure"}, {"conclusion": "skipped"}):
    assert not merges(runs={"conventional-commits-check.yaml": [RUN],
                            "lint-test.yaml": [RUN, {**RUN, "id": 2, **patch_values}]})
for unrelated in ("develop PR #41", "other PR #42"):
    assert not merges(runs={"conventional-commits-check.yaml": [RUN],
                            "lint-test.yaml": [{**RUN, "display_title": unrelated}]})
assert merges(pr=RELEASE_PR, release=True, reviews=[])
assert merges(pr=RELEASE_PR, release=True, after={**BEFORE, "charts/sentry": "37.1.0"})
assert merges(pr=RELEASE_PR, release=True, after={**PATCH, "charts/sentry-kubernetes": "0.5.0"})
assert not merges(pr=RELEASE_PR)
assert not merges(pr=PR, release=True)
assert not merges(pr={**RELEASE_PR, "head": {**RELEASE_PR["head"], "repo": {"id": 2}}}, release=True)
assert not merges(pr={**RELEASE_PR, "head": {**RELEASE_PR["head"], "ref": "another-branch"}}, release=True)
assert not merges(pr=RELEASE_PR, release=True, runs={workflow: [] for workflow in automerge.WORKFLOWS})
for after in (BEFORE, {**PATCH, "charts/sentry-kubernetes": "1.0.0"}, {**BEFORE, "charts/sentry": "36.9.9"},
              {**BEFORE, "charts/sentry": "37.1.0-rc.1"}, {**PATCH, "charts/new": "1.0.0"}):
    assert not merges(pr=RELEASE_PR, release=True, after=after)
assert not merges(pr=RELEASE_PR, release=True,
                  files=[*release_files(PATCH), {"filename": "README.md", "status": "modified"}])
files = list(release_files(PATCH))
files[1] = {**files[1], "patch": "-version: 37.0.0\n+version: 38.0.0"}
assert not merges(pr=RELEASE_PR, release=True, files=files)

# A failed merge call is retried, unless the PR got merged anyway
assert merges(pr=RELEASE_PR, release=True, failures=2) == 3
assert merges(pr=RELEASE_PR, release=True, failures=1, merged_on_failure=True) == 1
try:
    merges(pr=RELEASE_PR, release=True, failures=3)
    raise AssertionError("merge did not fail after 3 attempts")
except subprocess.CalledProcessError:
    pass
print("Automerge gate checks passed")
