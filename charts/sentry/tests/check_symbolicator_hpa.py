import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(api):
    values = {"symbolicator": {"enabled": True, "api": api}}
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    docs = [doc for doc in yaml.safe_load_all(result.stdout) if doc]

    def find(kinds):
        return [doc for doc in docs if doc["kind"] in kinds
                and doc["metadata"]["name"].endswith("symbolicator-api")]

    return find({"Deployment", "StatefulSet"}), find({"HorizontalPodAutoscaler"})


for use_deployment, kind in [(True, "Deployment"), (False, "StatefulSet")]:
    workloads, hpas = render({"usedeployment": use_deployment})
    assert [w["kind"] for w in workloads] == [kind]
    assert workloads[0]["spec"]["replicas"] == 1
    assert hpas == [], kind

    workloads, hpas = render({"usedeployment": use_deployment,
                              "autoscaling": {"enabled": True, "maxReplicas": 7}})
    assert "replicas" not in workloads[0]["spec"], kind
    assert len(hpas) == 1, f"no HPA for the symbolicator {kind}"
    spec = hpas[0]["spec"]
    assert spec["scaleTargetRef"] == {"apiVersion": "apps/v1", "kind": kind,
                                      "name": workloads[0]["metadata"]["name"]}
    assert (spec["minReplicas"], spec["maxReplicas"]) == (2, 7)
    metric = spec["metrics"][0]["containerResource"]
    containers = [c["name"] for c in workloads[0]["spec"]["template"]["spec"]["containers"]]
    assert metric["container"] in containers
    assert metric["target"]["averageUtilization"] == 50

print("Symbolicator HPA checks passed")
