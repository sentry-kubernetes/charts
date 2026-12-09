from pathlib import Path
import subprocess

import yaml


chart = Path(__file__).resolve().parents[1]
base = ["helm", "template", "test", str(chart), "--set", "user.create=false"]


def render(*args):
    result = subprocess.run([*base, *args], text=True, capture_output=True, check=True)
    return [d for d in yaml.safe_load_all(result.stdout) if d]


def find(docs, kind, suffix):
    return next(d for d in docs if d["kind"] == kind and d["metadata"]["name"].endswith(suffix))


def rejected(*args):
    result = subprocess.run([*base, *args], text=True, capture_output=True)
    return result.returncode != 0 and "validate-kafka-image.yaml" in result.stderr


docs = render()

# Broker: apache/kafka started directly, data on the bitnami path, bitnami's uid/gid kept.
spec = find(docs, "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
containers = {c["name"]: c for c in spec["initContainers"] + spec["containers"]}
kafka, fmt = containers["kafka"], containers["kafka-kraft-format"]
assert kafka["image"].endswith("apache/kafka:3.9.2"), kafka["image"]
assert kafka["command"] == ["/opt/kafka/bin/kafka-server-start.sh"]
assert fmt["image"] == kafka["image"] and fmt["imagePullPolicy"] == kafka["imagePullPolicy"]
# apache/kafka declares VOLUME /var/lib/kafka/data; mounting above it gets shadowed by the runtime.
for c in (kafka, fmt, containers["kafka-init"]):
    mounts = {m["name"]: m["mountPath"] for m in c["volumeMounts"]}
    assert mounts["data"] == "/bitnami/kafka", (c["name"], mounts)
# Existing PVCs hold 1001:1001 / 644 data; uid 1000 cannot open it where fsGroup is not applied.
assert spec["securityContext"]["fsGroup"] == 1001
for c in containers.values():
    assert c["securityContext"]["runAsUser"] == 1001, c["name"]
    assert c["securityContext"]["runAsGroup"] == 1001, c["name"]
config = find(docs, "ConfigMap", "-kafka-controller-configuration")["data"]["server.properties"]
assert "log.dir=/bitnami/kafka/data" in config

# Logs go to stdout only: the logs emptyDir counts against ephemeral storage.
log4j = find(docs, "ConfigMap", "-kafka-log4j-configuration")["data"]["log4j.properties"]
assert "log4j.rootLogger=INFO, stdout" in log4j and "FileAppender" not in log4j
log4j_mounts = [m for m in kafka["volumeMounts"] if m["name"] == "log4j-config"]
assert {m["mountPath"] for m in log4j_mounts} >= {"/opt/kafka/config/log4j.properties"}, log4j_mounts
env = {e["name"]: e.get("value") for e in kafka["env"]}
assert env.get("EXTRA_ARGS") == "-name kafkaServer", env.get("EXTRA_ARGS")  # no -loggc
# Not KAFKA_LOG4J_OPTS: `kubectl exec` CLI tools would inherit it and log INFO to stdout.
assert "KAFKA_LOG4J_OPTS" not in env
# Clearing kafka.log4j drops the extra mount instead of referencing a missing volume.
spec_nolog = find(render("--set", "kafka.log4j="), "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
kafka_nolog = next(c for c in spec_nolog["containers"] if c["name"] == "kafka")
assert not [m for m in kafka_nolog["volumeMounts"] if m["name"] == "log4j-config"]
assert not [v for v in spec_nolog["volumes"] if v["name"] == "log4j-config"]

# Kafka 4.x (Log4j 2) reads log4j2.yaml instead: same stdout-only config from the chart's ConfigMap.
log4j2_cm = find(docs, "ConfigMap", "-kafka-log4j2")
log4j2 = yaml.safe_load(log4j2_cm["data"]["log4j2.yaml"])["Configuration"]
assert list(log4j2["Appenders"]) == ["Console"], log4j2["Appenders"]
assert all("AppenderRef" not in logger for logger in log4j2["Loggers"]["Logger"])
mounts = {m["name"]: m for m in kafka["volumeMounts"]}
assert mounts["log4j2-config"]["mountPath"] == "/opt/kafka/config/log4j2.yaml"
assert mounts["log4j2-config"]["subPath"] == "log4j2.yaml"
volumes = {v["name"]: v for v in spec["volumes"]}
assert volumes["log4j2-config"]["configMap"]["name"] == log4j2_cm["metadata"]["name"]
docs_nolog2 = render("--set", "kafka.log4j2=")
spec_nolog2 = find(docs_nolog2, "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
assert not [d for d in docs_nolog2 if d["metadata"]["name"].endswith("-kafka-log4j2")]
assert not [v for v in spec_nolog2["volumes"] if v["name"] == "log4j2-config"]
kafka_nolog2 = next(c for c in spec_nolog2["containers"] if c["name"] == "kafka")
assert not [m for m in kafka_nolog2["volumeMounts"] if m["name"] == "log4j2-config"]

# A user controller.extraVolumes override keeps its volume and the log4j2 mount/volume pair.
extra = ["--set", "kafka.controller.extraVolumes[0].name=extra-volume",
         "--set-json", "kafka.controller.extraVolumes[0].emptyDir={}"]
spec_extra = find(render(*extra), "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
volumes_extra = {v["name"] for v in spec_extra["volumes"]}
assert {"extra-volume", "log4j2-config"} <= volumes_extra, volumes_extra
kafka_extra = next(c for c in spec_extra["containers"] if c["name"] == "kafka")
assert "log4j2-config" in {m["name"] for m in kafka_extra["volumeMounts"]}
# Overriding the global extraVolumes drops the log4j2 volume: its mount must go too.
spec_over = find(render("--set-json", 'kafka.extraVolumes=[{"name":"extra-volume","emptyDir":{}}]'),
                 "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
assert "extra-volume" in {v["name"] for v in spec_over["volumes"]}
kafka_over = next(c for c in spec_over["containers"] if c["name"] == "kafka")
assert "log4j2-config" not in {m["name"] for m in kafka_over["volumeMounts"]}
# Exact name match, list or template string: a volume whose name only contains log4j2-config is not ours.
for over in ('[{"name":"custom-log4j2-config","emptyDir":{}}]',
             '"- name: custom-log4j2-config\\n  emptyDir: {}"'):
    spec_sub = find(render("--set-json", "kafka.extraVolumes=" + over),
                    "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
    assert "custom-log4j2-config" in {v["name"] for v in spec_sub["volumes"]}
    kafka_sub = next(c for c in spec_sub["containers"] if c["name"] == "kafka")
    assert "log4j2-config" not in {m["name"] for m in kafka_sub["volumeMounts"]}

# Provisioning: no bitnami-only binaries or scripts.
job = find(docs, "Job", "-kafka-provisioning")["spec"]["template"]["spec"]
waits = [c for c in job["initContainers"] if c["name"] == "wait-for-available-kafka"]
assert len(waits) == 1 and "wait-for-port" not in str(waits[0])
script = "\n".join(job["containers"][0]["args"])
assert "/opt/kafka/bin/kafka-topics.sh" in script
assert "/opt/bitnami" not in script and "libkafka.sh" not in script
assert "--topic snuba-llm-proxy-cost" in script

# kraft.existingClusterIdSecret reaches the format init container, not only the broker.
spec = find(render("--set", "kafka.kraft.existingClusterIdSecret=my-id"), "StatefulSet", "-kafka-controller")["spec"]["template"]["spec"]
refs = [e["valueFrom"]["secretKeyRef"]["name"] for c in spec["initContainers"] + spec["containers"]
        for e in c.get("env", []) if e["name"] == "KAFKA_KRAFT_CLUSTER_ID"]
assert refs == ["my-id", "my-id"], refs

# Unsupported settings fail rendering while apache/kafka is in use, and only then.
assert rejected("--set", "kafka.listeners.client.protocol=SASL_PLAINTEXT")
assert rejected("--set", "kafka.listeners.interbroker.protocol=SSL", "--set", "kafka.tls.existingSecret=certs")
assert rejected("--set", "kafka.broker.replicaCount=1")
render("--set", "kafka.image.repository=bitnamilegacy/kafka", "--set", "kafka.listeners.client.protocol=SASL_PLAINTEXT")
render("--set", "kafka.enabled=false", "--set", "externalKafka.host=kafka", "--set", "externalKafka.port=9092",
       "--set", "kafka.listeners.client.protocol=SASL_PLAINTEXT")
print("Kafka image checks passed")
