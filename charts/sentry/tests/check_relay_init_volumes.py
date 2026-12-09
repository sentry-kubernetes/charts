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


def init_volume(name):
    """relay.init values with a volume called name that the init container mounts"""
    volume = {"name": name, "configMap": {"name": "relay-extra"}}
    return volume, {"volumes": [volume], "volumeMounts": [{"name": name, "mountPath": f"/extra/{name}"}]}


def check(values, name, expected):
    volumes, init_mounts = render(values)
    assert name in init_mounts, init_mounts
    # Every volume the init container mounts has to be defined on the pod
    assert set(init_mounts) <= {v["name"] for v in volumes}, (init_mounts, volumes)
    # and the pod defines it once
    assert [v for v in volumes if v["name"] == name] == [expected], volumes


volumes, _ = render({})
assert [v["name"] for v in volumes] == ["config", "credentials"], volumes

extra, init = init_volume("relay-init-extra")
check({"relay": {"init": init}}, "relay-init-extra", extra)

# A volume that the pod already defines keeps the pod's definition: one from
# relay.volumes or global.volumes,
pod_volume = {"name": "relay-init-extra", "emptyDir": {}}
check({"relay": {"init": init, "volumes": [pod_volume]}}, "relay-init-extra", pod_volume)
check({"relay": {"init": init}, "global": {"volumes": [pod_volume]}}, "relay-init-extra", pod_volume)

# or one of the chart's own volumes, when the chart renders it
_, init = init_volume("credentials")
check({"relay": {"init": init}}, "credentials", {"name": "credentials", "emptyDir": {}})

external_kafka_sasl = {
    "kafka": {"enabled": False},
    "externalKafka": {"host": "kafka", "port": 9092, "sasl": {
        "existingSecret": "kafka-sasl",
        "existingSecretKeys": {"mechanism": "mechanism", "username": "username", "password": "password"},
    }},
}
rendered_config, init = init_volume("rendered-config")
check({"relay": {"init": init}}, "rendered-config", rendered_config)
check({"relay": {"init": init}, **external_kafka_sasl}, "rendered-config", {"name": "rendered-config", "emptyDir": {}})

print("Relay init volume checks passed")
