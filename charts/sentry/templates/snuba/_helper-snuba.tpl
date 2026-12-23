{{- define "sentry.snuba.config" -}}
{{- $redisPass := include "sentry.redis.password" . -}}
{{- $redisSsl  := include "sentry.redis.ssl" . -}}
settings.py: |
  import os

  from snuba.settings import *

  env = os.environ.get

  DEBUG = env("DEBUG", "0").lower() in ("1", "true")

  # Granian worker recycling; unset or empty turns a limit off.
  API_WORKERS_LIFETIME = int(env("SNUBA_API_WORKERS_LIFETIME")) if env("SNUBA_API_WORKERS_LIFETIME") else None
  API_WORKERS_MAX_RSS = int(env("SNUBA_API_WORKERS_MAX_RSS")) if env("SNUBA_API_WORKERS_MAX_RSS") else None

{{- if .Values.ipv6 }}
  HOST = "::"
{{- end }}

{{- if .Values.kafka.enabled -}}
  {{ if .Values.kafka.provisioning.enabled }}

  # Set partition counts for provisioning topics from kafka chart.
  TOPIC_PARTITION_COUNTS = {
    {{- $numPartitions := .Values.kafka.provisioning.numPartitions -}}
    {{- range .Values.kafka.provisioning.topics }}
    {{ .name | quote }}: {{ default $numPartitions .partitions }},
    {{- end }}
  }
  {{- end -}}
{{- end }}

  {{- if ((.Values.kafkaTopicOverrides).prefix) }}
  SENTRY_CHARTS_KAFKA_TOPIC_PREFIX = {{ .Values.kafkaTopicOverrides.prefix | quote }}

  from snuba.utils.streams.topics import Topic
  for topic in Topic:
    KAFKA_TOPIC_MAP[topic.value] = f"{SENTRY_CHARTS_KAFKA_TOPIC_PREFIX}{topic.value}"
  {{- end }}

  # Clickhouse Options
  CLUSTERS = [
    {
      "host": env("CLICKHOUSE_HOST", {{ include "sentry.clickhouse.host" . | quote }}),
      "port": int({{ include "sentry.clickhouse.port" . }}),
      "secure": env("CLICKHOUSE_SECURE", "False").lower() in ("1", "true"),
      "ca_certs": env("CLICKHOUSE_CA_CERTS", None),
      "verify": env("CLICKHOUSE_VERIFY", "False").lower() in ("1", "true"),
      "user":  env("CLICKHOUSE_USER", "default"),
      "password": env("CLICKHOUSE_PASSWORD", ""),
      "max_connections": int(os.environ.get("CLICKHOUSE_MAX_CONNECTIONS", 100)),
      "database": env("CLICKHOUSE_DATABASE", "default"),
      "http_port": {{ include "sentry.clickhouse.http_port" . }},
      "storage_sets": {
          "cdc",
          "discover",
          "eap_items",
          "events",
          "events_ro",
          "metrics",
          "migrations",
          "outcomes",
          "querylog",
          "sessions",
          "transactions",
          "profiles",
          "functions",
          "replays",
          "search_issues",
          "spans",
          "events_analytics_platform",
          "events_analytics_platform_ro",
          "group_attributes",
          "metrics_summaries",
          "profile_chunks",
      },
      {{- /*
        External ClickHouse can be single-node or clustered. When singleNode is
        enabled, omit cluster settings.
      */}}
      {{- if .Values.externalClickhouse.singleNode }}
      "single_node": True,
      {{- else }}
      "single_node": False,
      "cluster_name": {{ include "sentry.clickhouse.cluster.name" . | quote }},
      "distributed_cluster_name": {{ include "sentry.clickhouse.distributed.cluster.name" . | quote }},
      {{- end }}
    },
  ]

  # Redis Options
  REDIS_HOST = {{ include "sentry.redis.host" . | quote }}
  REDIS_PORT = {{ include "sentry.redis.port" . }}
  {{- if or (not ($redisPass)) (.Values.externalRedis.existingSecret) (.Values.redis.auth.existingSecret) }}
  REDIS_PASSWORD = env("REDIS_PASSWORD", "")
  {{- else if $redisPass }}
  REDIS_PASSWORD = {{ $redisPass | quote }}
  {{- end }}

  {{- if .Values.redis.enabled }}
  REDIS_DB = int(env("REDIS_DB", {{ default 1 .Values.redis.db }}))
  {{- else }}
  REDIS_DB = int(env("REDIS_DB", {{ default 1 .Values.externalRedis.db }}))
  {{- end }}

  {{- if eq $redisSsl "true" }}
  REDIS_SSL = True
  {{- end }}

{{- if .Values.metrics.enabled }}
  DOGSTATSD_HOST = "{{ template "sentry.fullname" . }}-metrics"
  DOGSTATSD_PORT = 9125
{{- end }}

  {{ .Values.config.snubaSettingsPy | nindent 2 }}
{{- end -}}
