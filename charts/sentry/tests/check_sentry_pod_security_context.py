import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]
image = "sentry-image-under-test"
default = {"fsGroup": 999, "fsGroupChangePolicy": "OnRootMismatch"}


def security_contexts(values):
    """Pod securityContext of every workload that runs the sentry image"""
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.password=test",
         "--set", "cleanerfs.enabled=true", "--set", f"images.sentry.repository={image}", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    contexts = {}
    for doc in yaml.safe_load_all(result.stdout):
        if not doc or doc["kind"] not in ("Deployment", "StatefulSet", "Job", "CronJob"):
            continue
        spec = doc["spec"]["jobTemplate"]["spec"] if doc["kind"] == "CronJob" else doc["spec"]
        pod = spec["template"]["spec"]
        if any(c["image"].startswith(f"{image}:") for c in pod["containers"]):
            contexts[doc["metadata"]["name"]] = pod.get("securityContext")
    return contexts


def check(values, expected, overrides=None):
    contexts = security_contexts(values)
    assert {"test-sentry-web", "test-sentry-sentry-cleanerfs", "test-sentry-db-init",
            "test-sentry-user-create"} <= set(contexts), sorted(contexts)
    for name, context in contexts.items():
        assert context == (overrides or {}).get(name, expected), (name, context)


# sentry.podSecurityContext reaches every pod that runs the sentry image
check({}, default)
extra = {"runAsNonRoot": True, "seccompProfile": {"type": "RuntimeDefault"}}
check({"sentry": {"podSecurityContext": extra}}, {**default, **extra})

# with the component's own securityContext merged over it
hooks = {**default, "runAsUser": 1000}
check({"cleanerfs": {"securityContext": {"fsGroup": 1000}},
       "hooks": {"dbInit": {"securityContext": {"runAsUser": 1000}}, "securityContext": {"runAsUser": 2000}}},
      default, {"test-sentry-sentry-cleanerfs": {**default, "fsGroup": 1000},
                "test-sentry-db-init": hooks, "test-sentry-user-create": hooks})
# hooks.securityContext still applies when hooks.dbInit.securityContext is not set
hooks = {**default, "runAsUser": 2000}
check({"hooks": {"securityContext": {"runAsUser": 2000}}},
      default, {"test-sentry-db-init": hooks, "test-sentry-user-create": hooks})

# Unsetting fsGroup and fsGroupChangePolicy (OpenShift) leaves no securityContext
check({"sentry": {"podSecurityContext": {"fsGroup": None, "fsGroupChangePolicy": None}}}, None)

print("Sentry pod securityContext checks passed")
