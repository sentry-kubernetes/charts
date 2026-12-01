from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]
base = ["helm", "template", "test", str(chart), "--set", "user.create=false"]


def render(*args):
    result = subprocess.run([*base, *args], text=True, capture_output=True, check=True)
    return [d for d in yaml.safe_load_all(result.stdout) if d]


def find(docs, kind, suffix):
    return next(d for d in docs if d["kind"] == kind and d["metadata"]["name"].endswith(suffix))


docs = render()

for suffix in ("-redis-master", "-redis-replicas"):
    spec = find(docs, "StatefulSet", suffix)["spec"]["template"]["spec"]
    containers = {c["name"]: c for c in spec.get("initContainers", []) + spec["containers"]}
    redis = containers["redis"]
    assert redis["image"].endswith("docker.io/redis:7.0.11"), redis["image"]
    # uid/gid stay at 1001 (Bitnami's old value, also the subchart's own default): Redis
    # doesn't care which uid it runs as, and staying put means no ownership fix is needed
    # for data written by the old bitnamilegacy image.
    assert spec["securityContext"]["fsGroup"] == 1001, (suffix, spec["securityContext"])
    assert redis["securityContext"]["runAsUser"] == 1001, (suffix, redis["securityContext"])
    assert "volume-permissions" not in containers, (suffix, list(containers))

docs_metrics = render("--set", "redis.metrics.enabled=true")
spec = find(docs_metrics, "StatefulSet", "-redis-master")["spec"]["template"]["spec"]
exporter = next(c for c in spec["containers"] if c["name"] == "metrics")
assert "bitnamilegacy/redis-exporter" in exporter["image"], exporter["image"]
