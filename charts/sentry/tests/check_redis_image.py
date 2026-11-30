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
    containers = {c["name"]: c for c in spec["initContainers"] + spec["containers"]}
    redis, perms = containers["redis"], containers["volume-permissions"]
    assert redis["image"].endswith("docker.io/redis:7.0.11"), redis["image"]
    assert perms["image"] == redis["image"], (suffix, perms["image"])
    # Pre-existing data from the bitnamilegacy image (uid 1001) must become readable/
    # writable by the official image's uid (999) on upgrade; a no-op on a fresh install.
    assert spec["securityContext"]["fsGroup"] == 999, (suffix, spec["securityContext"])
    assert redis["securityContext"]["runAsUser"] == 999, (suffix, redis["securityContext"])
    assert perms["securityContext"]["runAsUser"] == 0, (suffix, perms["securityContext"])
    assert "chown -R 999:999 /data" in perms["command"][-1], (suffix, perms["command"])
    mounts = {m["name"]: m["mountPath"] for m in perms["volumeMounts"]}
    assert mounts["redis-data"] == "/data", (suffix, mounts)

docs_metrics = render("--set", "redis.metrics.enabled=true")
spec = find(docs_metrics, "StatefulSet", "-redis-master")["spec"]["template"]["spec"]
exporter = next(c for c in spec["containers"] if c["name"] == "metrics")
assert "bitnamilegacy/redis-exporter" in exporter["image"], exporter["image"]
