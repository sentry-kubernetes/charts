import json
from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]


def render(values, template):
    result = subprocess.run(
        ["helm", "template", "test", str(chart), "--set", "user.create=false",
         "--show-only", template, "-f", "-"],
        input=json.dumps(values), text=True, capture_output=True,
    )
    if result.returncode != 0 and "could not find template" in result.stderr:
        return None  # the template rendered nothing
    assert result.returncode == 0, result.stderr
    return yaml.safe_load(result.stdout)


# These consumers have autoscaling values; enabling them must create an HPA that
# targets the consumer's Deployment, and the Deployment must leave replicas to it
consumers = {
    "ingestFeedback": ("ingest/feedback/hpa-ingest-feedback.yaml",
                       "ingest/feedback/deployment-sentry-ingest-feedback.yaml",
                       "ingest-feedback"),
    "ingestMonitors": ("ingest/monitors/hpa-ingest-monitors.yaml",
                       "ingest/monitors/deployment-sentry-ingest-monitors.yaml",
                       "ingest-monitors"),
    "metricsConsumer": ("metrics/hpa-sentry-metrics-consumer.yaml",
                        "metrics/deployment-sentry-metrics-consumer.yaml",
                        "metrics-consumer"),
}
for key, (hpa_t, dep_t, name) in consumers.items():
    hpa_t, dep_t = "templates/sentry/" + hpa_t, "templates/sentry/" + dep_t

    assert render({}, hpa_t) is None, key
    assert render({}, dep_t)["spec"]["replicas"] == 1, key

    on = {"sentry": {key: {"autoscaling": {"enabled": True, "minReplicas": 2, "maxReplicas": 6,
                                           "targetCPUUtilizationPercentage": 70}}}}
    hpa = render(on, hpa_t)
    assert hpa["kind"] == "HorizontalPodAutoscaler", key
    assert hpa["spec"]["scaleTargetRef"]["name"] == "test-sentry-" + name, hpa["spec"]
    assert (hpa["spec"]["minReplicas"], hpa["spec"]["maxReplicas"]) == (2, 6), key
    metric = hpa["spec"]["metrics"][0]
    target = metric.get("containerResource") or metric["resource"]
    assert target["target"]["averageUtilization"] == 70, metric
    if "containerResource" in metric:
        container = render(on, dep_t)["spec"]["template"]["spec"]["containers"][0]["name"]
        assert target["container"] == container, (target, container)

    dep = render(on, dep_t)
    assert "replicas" not in dep["spec"], key
    assert dep["spec"]["strategy"]["type"] == "RollingUpdate", key

    # Disabling the consumer drops its HPA too
    off = {"sentry": {key: {"enabled": False, "autoscaling": {"enabled": True}}}}
    assert render(off, hpa_t) is None, key

    # The errors-only profile has no Deployment for it, so no HPA either
    errors_only = {"profiles": ["errors-only"], **on}
    assert render(errors_only, dep_t) is None, key
    assert render(errors_only, hpa_t) is None, key

print("consumer HPA checks passed")
