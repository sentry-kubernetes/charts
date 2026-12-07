import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(service):
    values = {"metrics": {"enabled": True, "service": service}}
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false",
         "--show-only", "templates/sentry/metrics/service-metrics.yaml", "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    # yaml.safe_load keeps the last of duplicate keys, so check for them in the text
    label_lines = result.stdout.split("labels:\n", 1)[1].split("spec:", 1)[0].splitlines()
    keys = [line.split(":", 1)[0].strip() for line in label_lines]
    assert len(keys) == len(set(keys)), keys
    return yaml.safe_load(result.stdout)["metadata"]["labels"]


default = render({})
assert default["app"] == "test-sentry-metrics" and default["role"] == "metrics"

labels = render({"labels": {"team": "obs", "shared": "new"},
                 "additionalLabels": {"legacy": "old", "shared": "old"}})
assert labels["team"] == "obs" and labels["legacy"] == "old"
assert labels["shared"] == "new"

# An empty string is a valid label value and still wins over the legacy map
labels = render({"labels": {"shared": ""}, "additionalLabels": {"shared": "old"}})
assert labels["shared"] == "", labels

assert render({"additionalLabels": {"legacy": "old"}})["legacy"] == "old"

overrides = {"app": "custom", "release": "custom", "role": "custom", "chart": "custom",
             "heritage": "custom", "app.kubernetes.io/name": "custom"}
labels = render({"labels": overrides, "additionalLabels": overrides})
for key in overrides:
    assert labels[key] == default[key], key

print("Metrics Service label checks passed")
