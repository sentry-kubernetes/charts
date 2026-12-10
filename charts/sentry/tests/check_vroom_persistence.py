import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(vroom_claim="", profiles_claim=""):
    values = {
        "sentry": {"features": {"enableProfiling": True}},
        "vroom": {"persistence": {"existingClaim": vroom_claim}},
        "filestore": {"profiles": {"filesystem": {"persistence": {"existingClaim": profiles_claim}}}},
    }
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    docs = [d for d in yaml.safe_load_all(result.stdout) if d]
    pvcs = {d["metadata"]["name"] for d in docs if d["kind"] == "PersistentVolumeClaim"}
    vroom = next(d for d in docs if d["kind"] == "Deployment" and d["metadata"]["name"] == "test-sentry-vroom")
    volume = next(v for v in vroom["spec"]["template"]["spec"]["volumes"] if v["name"] == "vroom-storage")
    return volume["persistentVolumeClaim"]["claimName"], pvcs


claim, pvcs = render()
assert claim == "sentry-vroom-pvc" and "sentry-vroom-pvc" in pvcs, (claim, pvcs)

# The chart skips sentry-vroom-pvc for this claim, so vroom has to mount it
claim, pvcs = render(profiles_claim="profiles-claim")
assert claim == "profiles-claim" and "sentry-vroom-pvc" not in pvcs, (claim, pvcs)

# vroom mounts its own existingClaim, so sentry-vroom-pvc would go unused
claim, pvcs = render(vroom_claim="vroom-claim")
assert claim == "vroom-claim" and "sentry-vroom-pvc" not in pvcs, (claim, pvcs)

claim, pvcs = render(vroom_claim="vroom-claim", profiles_claim="profiles-claim")
assert claim == "vroom-claim" and "sentry-vroom-pvc" not in pvcs, (claim, pvcs)

# An existingClaim that names the chart's PVC keeps it, as before
claim, pvcs = render(vroom_claim="sentry-vroom-pvc")
assert claim == "sentry-vroom-pvc" and "sentry-vroom-pvc" in pvcs, (claim, pvcs)

print("Vroom persistence checks passed")
