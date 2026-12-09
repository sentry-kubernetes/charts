import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(values):
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false",
         "--show-only", "templates/relay/deployment-relay.yaml", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    spec = yaml.safe_load(result.stdout)["spec"]["template"]["spec"]
    init_mounts = [m["name"] for m in next(
        c for c in spec["initContainers"] if c["name"] == "sentry-relay-init")["volumeMounts"]]
    return spec["volumes"], init_mounts


def names(volumes):
    return [v["name"] for v in volumes]


volumes, init_mounts = render({})
assert names(volumes) == ["config", "credentials"], volumes

init = {
    "volumes": [{"name": "relay-init-extra", "emptyDir": {}}],
    "volumeMounts": [{"name": "relay-init-extra", "mountPath": "/extra"}],
}

volumes, init_mounts = render({"relay": {"init": init}})
assert "relay-init-extra" in init_mounts, init_mounts
# Every volume the init container mounts has to be defined on the pod
assert set(init_mounts) <= set(names(volumes)), (init_mounts, volumes)

# A volume declared in relay.volumes or global.volumes as well as in
# relay.init.volumes stays defined once on the pod, as the pod-level entry
pod_volume = {"name": "relay-init-extra", "configMap": {"name": "relay-extra"}}
for values in (
    {"relay": {"init": init, "volumes": [pod_volume]}},
    {"relay": {"init": init}, "global": {"volumes": [pod_volume]}},
):
    volumes, init_mounts = render(values)
    assert "relay-init-extra" in init_mounts, init_mounts
    assert set(init_mounts) <= set(names(volumes)), (init_mounts, volumes)
    assert [v for v in volumes if v["name"] == "relay-init-extra"] == [pod_volume], volumes

print("Relay init volume checks passed")
