import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(init):
    values = {"relay": {"init": init}}
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false",
         "--show-only", "templates/relay/deployment-relay.yaml", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    spec = yaml.safe_load(result.stdout)["spec"]["template"]["spec"]
    volumes = [v["name"] for v in spec["volumes"]]
    init_mounts = [m["name"] for m in next(
        c for c in spec["initContainers"] if c["name"] == "sentry-relay-init")["volumeMounts"]]
    return volumes, init_mounts


volumes, init_mounts = render({})
assert volumes == ["config", "credentials"], volumes

volumes, init_mounts = render({
    "volumes": [{"name": "relay-init-extra", "emptyDir": {}}],
    "volumeMounts": [{"name": "relay-init-extra", "mountPath": "/extra"}],
})
assert "relay-init-extra" in init_mounts, init_mounts
# Every volume the init container mounts has to be defined on the pod
assert set(init_mounts) <= set(volumes), (init_mounts, volumes)

print("Relay init volume checks passed")
