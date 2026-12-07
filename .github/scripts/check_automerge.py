from unittest.mock import patch

import automerge


PR = {
    "state": "open", "base": {"ref": "develop"}, "draft": False, "mergeable": True,
    "labels": [{"name": "automerge"}], "head": {"sha": "current"},
}
REVIEW = {"user": {"id": 5103928}, "state": "APPROVED", "commit_id": "current"}
RUN = {"id": 1, "created_at": "2026-01-01", "display_title": "develop PR #42",
       "status": "completed", "conclusion": "success"}


def merges(*, pr=PR, reviews=(REVIEW,), runs=None, refreshed=None):
    seen = []
    if runs is None:
        runs = {workflow: [RUN] for workflow in automerge.WORKFLOWS}

    def api(path, **request):
        if path == "issues":
            return [[{"number": 41}, {"number": 42, "pull_request": {}}]]
        if path == "pulls/42":
            response = refreshed if seen and refreshed is not None else pr
            seen.append(path)
            return response
        if path == "pulls/42/reviews":
            return [[review] for review in reviews]
        if path.startswith("actions/workflows/"):
            assert request["head_sha"] == "current" and request["event"] == "pull_request"
            return [{"workflow_runs": runs[path.split("/")[2]]}]
        assert path == "pulls/42/merge", path
        assert request == {"method": "PUT", "env": {"GH_TOKEN": "merge"},
                           "sha": "current", "merge_method": "squash"}
        seen.append(path)
        return {"merged": True}

    with patch.object(automerge, "api", api), patch.object(automerge.time, "sleep"):
        automerge.automerge({"GH_TOKEN": "merge"})
    return "pulls/42/merge" in seen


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
print("Automerge gate checks passed")
