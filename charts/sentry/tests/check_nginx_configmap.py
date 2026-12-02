import subprocess
from pathlib import Path

import yaml


chart = Path(__file__).resolve().parents[1]


def render(release, values):
    args = [
        "helm", "template", release, str(chart),
        "--set", "user.create=false",
        "--set", "nginx.enabled=true",
    ]
    for key, value in values.items():
        args += ["--set", f"{key}={value}"]
    result = subprocess.run(args, capture_output=True, text=True, check=True)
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
# own context, where .Chart.Name is "nginx". Every case below must render the
# same name on both sides, and an explicit existingServerConfigConfigmap must be
# kept as is: installations that pinned it to work around the old mismatch
# reference that name, and a rename would leave them without their ConfigMap.
cases = [
    ("sentry", {}, "sentry-nginx"),
    ("t", {}, "t-sentry-nginx"),
    ("my-release", {}, "my-release-sentry-nginx"),
    ("sentry-nginx", {}, "sentry-nginx-nginx"),
    ("custom", {"fullnameOverride": "smoke"}, "custom-sentry-nginx"),
    ("t", {"nameOverride": "foo"}, "t-sentry-nginx"),
    (
        "custom",
        {"fullnameOverride": "smoke", "nginx.existingServerConfigConfigmap": "smoke-nginx"},
        "smoke-nginx",
    ),
]

for release, values, expected in cases:
    created, mounted = nginx_config_mount(render(release, values))
    assert created == expected, f"release {release} {values}: created {created}, expected {expected}"
    assert mounted == created, f"release {release} {values}: mounts {mounted}, created {created}"

print("nginx server config ConfigMap name checks passed")
