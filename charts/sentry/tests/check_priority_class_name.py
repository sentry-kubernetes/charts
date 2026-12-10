import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]
web = "templates/sentry/web/deployment-sentry-web.yaml"


def render(values, template):
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false",
         "--show-only", template, "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    return yaml.safe_load(result.stdout)["spec"]["template"]["spec"]


assert "priorityClassName" not in render({}, web)

# A volume rendered after sentry.web.priorityClassName must not break the web
# Deployment: one from sentry.web.volumes, global.volumes or the GeoIP volume
priority = {"sentry": {"web": {"priorityClassName": "web"}}}
extra = {"name": "extra", "emptyDir": {}}
geodata = {"existingSecret": "geoip", "volumeName": "geoip", "mountPath": "/usr/share/GeoIP",
           "path": "/usr/share/GeoIP/GeoLite2-City.mmdb"}
cases = [
    (priority, "sentry-data"),
    ({"sentry": {"web": {"priorityClassName": "web", "volumes": [extra]}}}, "extra"),
    ({**priority, "global": {"volumes": [extra]}}, "extra"),
    ({**priority, "geodata": geodata}, "geoip"),
]
for values, volume in cases:
    spec = render(values, web)
    assert spec.get("priorityClassName") == "web", values
    assert volume in [v["name"] for v in spec["volumes"]], (values, spec["volumes"])

# Each ingest consumer reads its own priorityClassName
consumers = {
    "ingestConsumerEvents": "templates/sentry/ingest/events/deployment-sentry-ingest-consumer-events.yaml",
    "ingestConsumerAttachments": "templates/sentry/ingest/attachments/deployment-sentry-ingest-consumer-attachments.yaml",
    "ingestConsumerTransactions": "templates/sentry/ingest/transactions/deployment-sentry-ingest-consumer-transactions.yaml",
}
values = {"sentry": {key: {"priorityClassName": key} for key in consumers}}
for key, template in consumers.items():
    assert render(values, template).get("priorityClassName") == key, key

only_events = {"sentry": {"ingestConsumerEvents": {"priorityClassName": "events"}}}
assert "priorityClassName" not in render(only_events, consumers["ingestConsumerAttachments"])

print("priorityClassName checks passed")
