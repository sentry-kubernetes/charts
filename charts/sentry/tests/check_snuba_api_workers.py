"""snuba.api.workersMaxRss / workersLifetime must reach Snuba's settings."""
from pathlib import Path
import subprocess
import tempfile

import yaml

CHART = Path(__file__).resolve().parents[1]
NAMES = ("SNUBA_API_WORKERS_MAX_RSS", "SNUBA_API_WORKERS_LIFETIME")


def render(api):
    with tempfile.NamedTemporaryFile("w", suffix=".yaml") as values:
        yaml.safe_dump({"user": {"password": "x"}, "snuba": {"api": api}}, values)
        values.flush()
        out = subprocess.run(
            ["helm", "template", "s", str(CHART), "-f", values.name],
            check=True, text=True, capture_output=True,
        ).stdout
    docs = [d for d in yaml.safe_load_all(out) if d]
    find = lambda kind, name: next(d for d in docs if d["kind"] == kind and d["metadata"]["name"] == name)
    env = find("Deployment", "s-sentry-snuba-api")["spec"]["template"]["spec"]["containers"][0]["env"]
    env = [(e["name"], e.get("value")) for e in env if e["name"] in NAMES]
    assert len(env) == len(NAMES), f"duplicate or missing env: {env}"
    env = dict(env)

    settings = find("ConfigMap", "s-sentry-snuba")["data"]["settings.py"]
    lines = [l for l in settings.splitlines() if l.startswith(("API_WORKERS_MAX_RSS", "API_WORKERS_LIFETIME"))]
    scope = {"env": env.get}
    exec("\n".join(lines), scope)
    return scope["API_WORKERS_MAX_RSS"], scope["API_WORKERS_LIFETIME"]


CASES = [
    ({}, (1024, 86400)),
    ({"workersMaxRss": 2048, "workersLifetime": 2592000}, (2048, 2592000)),
    ({"workersMaxRss": "", "workersLifetime": ""}, (None, None)),
    ({"workersMaxRss": None, "workersLifetime": None}, (None, None)),
    ({"env": [{"name": "SNUBA_API_WORKERS_MAX_RSS", "value": "512"}]}, (512, 86400)),
]
for api, expected in CASES:
    actual = render(api)
    assert actual == expected, f"{api}: expected {expected}, got {actual}"
print("snuba-api worker limits OK")
