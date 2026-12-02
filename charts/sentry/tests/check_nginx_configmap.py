import json
import subprocess
from pathlib import Path

import yaml


chart = Path(__file__).resolve().parents[1]


def merge(base, extra):
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            merge(base[key], value)
        else:
            base[key] = value
    return base


def render(release, values):
    settings = merge({"user": {"create": False}, "nginx": {"enabled": True}}, values)
    result = subprocess.run(
        ["helm", "template", release, str(chart), "-f", "-"],
        input=json.dumps(settings), text=True, capture_output=True, check=True,
    )
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


def nginx_config_mount(docs):
    """Name of the nginx server config ConfigMap and the name the Deployment mounts."""
    configmaps = [
        doc for doc in docs
        if doc["kind"] == "ConfigMap" and "server-config.conf" in doc.get("data", {})
    ]
    deployments = [
        doc for doc in docs
        if doc["kind"] == "Deployment"
        and any(
            volume["name"] == "nginx-server-config"
            for volume in doc["spec"]["template"]["spec"].get("volumes", [])
        )
    ]
    assert len(configmaps) == 1, f"expected one nginx server config ConfigMap, got {len(configmaps)}"
    assert len(deployments) == 1, f"expected one nginx Deployment, got {len(deployments)}"
    volume = next(
        volume for volume in deployments[0]["spec"]["template"]["spec"]["volumes"]
        if volume["name"] == "nginx-server-config"
    )
    return configmaps[0]["metadata"]["name"], volume["configMap"]["name"]


# The nginx subchart resolves nginx.existingServerConfigConfigmap with tpl in its
# own context, where .Chart.Name is "nginx", so only that reference defines the
# mounted name. The chart default is named by a helper that renders the same in
# both contexts. An explicit reference keeps the legacy name the chart always
# generated: it either points at an external ConfigMap the chart must not take
# over, or at a name the subchart renders differently from the parent.
def nginx_ref(ref):
    return {"nginx": {"existingServerConfigConfigmap": ref}}


cases = [
    ("sentry", {}, "sentry-nginx", "sentry-nginx"),
    ("t", {}, "t-sentry-nginx", "t-sentry-nginx"),
    ("my-release", {}, "my-release-sentry-nginx", "my-release-sentry-nginx"),
    ("sentry-nginx", {}, "sentry-nginx-nginx", "sentry-nginx-nginx"),
    ("custom", {"fullnameOverride": "smoke"}, "custom-sentry-nginx", "custom-sentry-nginx"),
    ("t", {"nameOverride": "foo"}, "t-sentry-nginx", "t-sentry-nginx"),
    (
        "t",
        nginx_ref('{{ include "sentry.nginxConfigName" . }}'),
        "t-sentry-nginx",
        "t-sentry-nginx",
    ),
    (
        "custom",
        merge({"fullnameOverride": "smoke"}, nginx_ref("smoke-nginx")),
        "smoke-nginx",
        "smoke-nginx",
    ),
    ("custom", nginx_ref("my-external-config"), "custom-sentry-nginx", "my-external-config"),
    (
        "custom",
        merge({"fullnameOverride": "nginx"}, nginx_ref("{{ .Chart.Name }}-nginx")),
        "nginx-nginx",
        "nginx-nginx",
    ),
]

for release, values, expected_created, expected_mounted in cases:
    created, mounted = nginx_config_mount(render(release, values))
    assert created == expected_created, (
        f"release {release} {values}: created {created}, expected {expected_created}"
    )
    assert mounted == expected_mounted, (
        f"release {release} {values}: mounts {mounted}, expected {expected_mounted}"
    )

print("nginx server config ConfigMap name checks passed")
