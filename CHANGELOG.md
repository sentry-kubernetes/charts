# Changelog

The changelog below refers to the main `sentry` chart only.

## Upgrading to Chart 37.3.0

Chart `37.3.0` targets [Sentry 26.12.2](https://github.com/getsentry/self-hosted/releases/tag/26.12.2).

- Security: 26.12.2 patches [GHSA-x4jw-r9rx-mjqh](https://github.com/getsentry/sentry/security/advisories/GHSA-x4jw-r9rx-mjqh) (critical, unauthenticated file disclosure and denial of service in SAML SSO). Every Sentry version from 20.6.0 is affected if at least one organization uses SAML SSO, which includes the Azure Active Directory, Okta, OneLogin and generic SAML2 providers. Upgrade as soon as possible. If untrusted users could reach the instance, the advisory also recommends rotating `system.secret-key` after the upgrade, which signs out all users. If you pin `images.sentry.tag`, move it to 26.12.2.
- Upgrade your ClickHouse to `26.8.36.3` or newer **before** upgrading the chart from Sentry 26.11.0 or older. Snuba refuses to run migrations against an older ClickHouse since 26.12.0 ([getsentry/snuba#8832](https://github.com/getsentry/snuba/pull/8832)), so the `snuba-migrate` hook fails.
- `snuba-api` now replaces a Granian worker that uses more than 1024 MiB or is older than 24 hours. Tune this with the new values `snuba.api.workersMaxRss` (MiB) and `snuba.api.workersLifetime` (seconds); an empty string turns a limit off. If you set `snuba.api.resources.limits.memory` below about 1 GiB, lower `snuba.api.workersMaxRss` to stay under it. `SNUBA_API_WORKERS_MAX_RSS` and `SNUBA_API_WORKERS_LIFETIME` entries in `snuba.api.env` still take precedence.
- Self-hosted also bumped memcached, valkey and pgbouncer images and lowered the minimum Docker version back to 19.03.6. Those do not apply to this chart (it uses subcharts or external services, and does not run the installer).

## Upgrading to Chart 37.2.0

Chart `37.2.0` targets [Sentry 26.12.1](https://github.com/getsentry/self-hosted/releases/tag/26.12.1) and skips [26.12.0](https://github.com/getsentry/self-hosted/releases/tag/26.12.0).

- Security: 26.12.1 patches [GHSA-x792-wfg4-r4jr](https://github.com/getsentry/symbolicator/security/advisories/GHSA-x792-wfg4-r4jr) (SSRF in Symbolicator). Upgrade if you run Sentry 26.12.0 or 26.4.2. If you pin `images.symbolicator.tag`, move it to 26.12.1.
- Upgrade your ClickHouse to `26.8.36.3` or newer **before** upgrading the chart. Snuba refuses to run migrations against an older ClickHouse since 26.12.0 ([getsentry/snuba#8832](https://github.com/getsentry/snuba/pull/8832)).
- The `launchpad` image is now distroless (no shell, no `rm`) and runs as uid 65532. The launchpad-taskworker liveness probe now uses `python3` instead of `rm`. If you override `launchpadTaskWorker.livenessProbe` commands or mount volumes the launchpad user must write to, adjust them.
- Replay recordings in the default filestore are never cleaned up, because they have no database rows. Since 26.12.0, `sentry cleanup` prunes recordings that live in a dedicated local `replay.storage.backend: filesystem` directory. The chart default is unchanged (`replay.storage.backend: ""`). To opt in, set `replay.storage.backend: filesystem` with its own `replay.storage.filesystem.path` and move the existing recordings (`<retention_days>/<project_id>/<replay_id>/…` directories) there first, or they stop playing back.
- Feature flags changed in `sentry.conf.py`: removed `workflow-engine-ui`, `workflow-engine-rule-serializers`, `discover-saved-queries-deprecation` and the `tracemetrics-*` flags `equations-in-alerts`, `equations-in-explore`, `multi-metric-selection-in-dashboards`, `units-ui`, `stats-bytes-ui`. Added `ourlogs-regex-searches`, `tracemetrics-dashboard-table` and `tracemetrics-otlp-histograms`.
- Self-hosted also bumped nginx, memcached, valkey, postgres and kafka images, pinned the smtp image, raised the minimum Docker version to 23.0, set the SeaweedFS lifecycle TTL fast path for the nodestore and profiles buckets, fixed the ClickHouse 25.8.28 upgrade step and the installer's error reporting, and changed the `SENTRY_DISALLOWED_IPS` comment in `sentry.conf.py`. Those do not apply to this chart (it uses subcharts or external services, and does not run the installer).

## Upgrading to Chart 37.1.0

- Kafka 4.x uses Log4j 2 and ignores `kafka.log4j`: it reads `/opt/kafka/config/log4j2.yaml`, whose default writes hourly-rolled files to the `logs` emptyDir. The chart now also sets a console-only `kafka.log4j2`, mounted there from a new `<release>-kafka-log4j2` ConfigMap; Kafka 3.x ignores it. The default `kafka.image.tag` stays 3.9.2. If you run `apache/kafka` 4.x with a custom `kafka.log4j`, port it to `kafka.log4j2` (Log4j 2 format).

## Upgrading to Chart 36.2.0

- New values `sentry.taskBroker.store.postgres.migrationHost`, `migrationPort` and
  `migrationQueryParams` give the migrate Job its own connection, for example to
  the primary while the brokers use a transaction-mode pooler. See
  [Taskbroker store](charts/sentry/README.md#taskbroker-store).
- Set `hooks.taskbrokerMigrate.enabled: false` to skip TaskBroker migrations.
  `sentry.taskBroker.hooks.skipMigrateJob: true` remains supported as a deprecated
  alias. Migrations still run pre-upgrade, independently of `hooks.preUpgrade`,
  so they finish before brokers are updated with `asHook: false` and `--wait`.
- `hooks.enabled: false` no longer fails the render for postgres TaskBrokers.
  If you disable migrations, run `taskbroker --run migrations` against the
  PostgreSQL primary yourself.

- Each postgres taskbroker can use its own database through `brokers[].store.postgres` (see [Taskbroker store](charts/sentry/README.md#taskbroker-store)). The migrate hook now renders one Job and ConfigMap per distinct database, named `<fullname>-taskbroker-migrate-<broker>` instead of `<fullname>-taskbroker-migrate`. With `hooks.removeOnSuccess: false`, the old `<fullname>-taskbroker-migrate` Job and ConfigMap stay in the namespace after the upgrade. They are harmless; delete them by hand if you want:

  ```bash
  kubectl -n <namespace> delete job,configmap <fullname>-taskbroker-migrate
  ```

- If `redis.enabled` is true (the default), the bundled Redis image changes from `bitnamilegacy/redis:7.0.11-debian-11-r12` to the official `redis:7.0.11` image (same Redis version). The `bitnami/redis` subchart is kept; its start scripts already `exec redis-server` directly, with no Bitnami entrypoint involved, so no command/arg changes were needed. `runAsUser`/`fsGroup` stay at `1001` (the subchart's existing default, originally Bitnami's uid) rather than switching to the official image's own uid 999 -- Redis doesn't care which uid it runs as, and staying put means an upgrade from the bitnamilegacy image needs no ownership fix at all. A plain upgrade rolls the replicas, then the master, same as any other image bump.

  If you have your own override of `redis.image`, keep the previous image explicitly:

  ```yaml
  redis:
    image:
      repository: bitnamilegacy/redis
      tag: 7.0.11-debian-11-r12
  ```

  Not tested with `redis.tls.enabled: true` or `redis.auth.sentinel: true` -- if you use either, verify in a non-production environment first.

## Upgrading to Chart 36.1.0

Chart `36.1.0` targets [Sentry 26.11.0](https://github.com/getsentry/self-hosted/releases/tag/26.11.0). No self-hosted hard stop lies between 26.10.1 and 26.11.0.

- Upgrade your ClickHouse to `26.8.36.3`. Self-hosted moved from Altinity `25.8` to the official `clickhouse/clickhouse-server:26.8.36.3` image because the fix for [CVE-2026-116366](https://www.cve.org/cverecord?id=CVE-2026-116366) (unauthenticated remote code execution) was not backported to the upstream 25.x line. This chart's CI and the ClickHouse examples in the [README](README.md) now use that image. Snuba's minimum stays at `25.8.16`, so the chart upgrade does not wait on the ClickHouse upgrade; Snuba only logs a warning for versions newer than `26.8.36.3`.
  - On x86, ClickHouse 26.8 requires AVX2. Check each node that can run ClickHouse with `grep avx2 /proc/cpuinfo`, or pin ClickHouse to nodes that support it.
  - Snapshot the ClickHouse volumes before the major version bump.
  - Self-hosted moved `allow_nullable_key` from the top level of `config.xml` into `<merge_tree>`, where ClickHouse reads it. If your ClickHouse config sets it at the top level, move it too.
- `SENTRY_TSDB` is now `sentry.tsdb.snuba.SnubaTSDB`. Sentry 26.11.0 deleted `RedisSnubaTSDB` (an alias of `SnubaTSDB`) and now maps the old name to `SnubaTSDB` with a deprecation warning, so behaviour does not change. If you set `SENTRY_TSDB` in `config.sentryConfPy`, switch to the new class path.
- Self-hosted also fixed its Postgres volume creation, its SeaweedFS KEK recovery and its external-Kafka patch. Those do not apply to this chart (Compose-only install scripts and optional modifications).

## Upgrading to Chart 36.0.0

### Breaking: Kafka image

If `kafka.enabled` is true (the default), the bundled Kafka image changes from `bitnamilegacy/kafka:3.7.1-debian-12-r4` to the official `apache/kafka:3.9.2`, which also upgrades Kafka from 3.7.1 to 3.9.2. Installations using `externalKafka` are unaffected.

What does not change, so existing data is reused in place: the data path (`/bitnami/kafka`), the uid/gid and `fsGroup` (1001), the KRaft cluster ID and `server.properties`, which the kafka chart still renders. The upgrade is a normal rolling restart of the Kafka controllers. It was tested on a 3-node KRaft cluster under continuous produce traffic: same cluster ID, all topics and messages kept, no under-replicated partitions.

The KRaft `metadata.version` is not changed by the upgrade: an existing cluster stays at `3.7-IV4` and keeps running with the 3.7 metadata features. This keeps a rollback to the 3.7.1 image possible (tested: a node rolled back to `bitnamilegacy/kafka:3.7.1-debian-12-r4` rejoined with its data). Once you no longer need a rollback, you can finalize the upgrade; after that, going back to 3.7 is no longer possible:

```bash
kubectl -n <namespace> exec <release>-kafka-controller-0 -c kafka -- \
  /opt/kafka/bin/kafka-features.sh --bootstrap-server localhost:9092 upgrade --metadata 3.9
```

New installations are formatted with `metadata.version` 3.9 and cannot run the 3.7 image.

Kafka now logs to stdout only. The image's default `log4j.properties` writes hourly-rolled files and `kafka-server-start.sh` writes a GC log, both into the `logs` emptyDir, which would grow until the pod is evicted for exceeding its ephemeral-storage limit. The chart sets a console-only `kafka.log4j` (same loggers and levels as Kafka's default), mounts it at `/opt/kafka/config/log4j.properties` with `kafka.controller.extraVolumeMounts`, and drops `-loggc` with `EXTRA_ARGS=-name kafkaServer` in `kafka.controller.extraEnvVars`. This matches what the Bitnami image did.

Before upgrading:

- Snapshot the Kafka PVCs.
- Remove overrides of `kafka.image.*`, `kafka.controller.command`, `kafka.controller.args`, `kafka.controller.initContainers`, `kafka.controller.extraEnvVars`, `kafka.controller.extraVolumeMounts`, `kafka.controller.persistence.mountPath`, `kafka.controller.logPersistence.mountPath`, `kafka.provisioning.command`, `kafka.provisioning.args` and `kafka.provisioning.initContainers`, or merge them with the new defaults. The chart now sets these to start `apache/kafka` directly, because the Bitnami entrypoint and scripts do not exist in that image.
- Do not set `kafka.controller.persistence.mountPath` to `/var/lib/kafka`. The image declares `VOLUME /var/lib/kafka/data`, and the container runtime would mount an ephemeral directory over the Kafka data directory.
- Do not change the Kafka uid/gid to 1000 (the image's own `appuser`). Existing data is owned by 1001 with mode 644, and `fsGroup` is not applied to every volume type (for example `hostPath` / local-path), so the brokers would fail with `AccessDeniedException`.
- A custom `kafka.log4j` / `kafka.existingLog4jConfigMap` replaces the console-only default and is still used. It must be a log4j 1.x `log4j.properties` file (Kafka 3.9 uses reload4j). Avoid file appenders, or give `kafka.controller.logPersistence` enough space.

Not supported with `apache/kafka` yet. These now fail at render time with an explanation:

- SASL or TLS on any listener (`kafka.listeners.*.protocol` containing `SASL` or `SSL`). The image has no `openssl` for PEM keystores, and SCRAM users are not created when KRaft storage is formatted.
- Broker-only nodes (`kafka.broker.replicaCount > 0`). Only `kafka.controller.*` is converted; use `kafka.controller.replicaCount`.

To defer the migration, explicitly keep the old image by setting `kafka.image.repository: bitnamilegacy/kafka` and `kafka.image.tag: 3.7.1-debian-12-r4`, and reset the overrides listed above:

```yaml
kafka:
  image:
    repository: bitnamilegacy/kafka
    tag: 3.7.1-debian-12-r4
  controller:
    command: []
    args: []
    initContainers: []
    extraEnvVars: []
    extraVolumeMounts: []
    logPersistence:
      mountPath: /opt/bitnami/kafka/logs
  provisioning:
    command: []
    args: []
    initContainers: []
    waitForKafka: true
```

The render-time check only applies to `apache/kafka`. This does not restore maintenance or security updates for the Bitnami image.

### New Kafka topic

`snuba-llm-proxy-cost` is now provisioned with replication factor `kafka.provisioning.replicationFactor`. Snuba previously created it on its own with replication factor 1. Provisioning only creates missing topics, so on an existing installation, raise its replication factor manually, for example:

```bash
kubectl -n <namespace> exec <release>-kafka-controller-0 -c kafka -- bash -c '
echo "{\"version\":1,\"partitions\":[{\"topic\":\"snuba-llm-proxy-cost\",\"partition\":0,\"replicas\":[0,1,2]}]}" > /tmp/r.json
/opt/kafka/bin/kafka-reassign-partitions.sh --bootstrap-server localhost:9092 --reassignment-json-file /tmp/r.json --execute'
```

## Upgrading to Chart 35.0.0

### Breaking: PgBouncer image and authentication

If `pgbouncer.enabled` is true, the default image changes from `bitnamilegacy/pgbouncer` to `edoburu/pgbouncer:v1.25.2-p0`. Sentry remains on 26.10.1. Installations with PgBouncer disabled are unaffected.

- Remove an explicit `pgbouncer.authType: md5` override or change it to `scram-sha-256`, the new default. The edoburu entrypoint stores an MD5-only password when configured for MD5, which cannot authenticate to a SCRAM PostgreSQL backend. The new default works with both SCRAM and MD5 PostgreSQL backends; it does not require changing PostgreSQL's password storage.
- The chart translates its built-in connection and pool values to both image dialects. Custom entries in `pgbouncer.env` must use edoburu's names instead of Bitnami's names:

  | Bitnami | edoburu |
  |---|---|
  | `POSTGRESQL_HOST`, `POSTGRESQL_PORT` | `DB_HOST`, `DB_PORT` |
  | `POSTGRESQL_USERNAME`, `POSTGRESQL_PASSWORD` | `DB_USER`, `DB_PASSWORD` |
  | `PGBOUNCER_DATABASE`, `PGBOUNCER_PORT` | `DB_NAME`, `LISTEN_PORT` |
  | `PGBOUNCER_AUTH_TYPE`, `PGBOUNCER_POOL_MODE` | `AUTH_TYPE`, `POOL_MODE` |
  | `PGBOUNCER_MAX_CLIENT_CONN`, `PGBOUNCER_DEFAULT_POOL_SIZE` | `MAX_CLIENT_CONN`, `DEFAULT_POOL_SIZE` |
  | `PGBOUNCER_MIN_POOL_SIZE` | `MIN_POOL_SIZE` |

  Do not strip prefixes blindly: check other custom options against the [image's supported variables](https://github.com/edoburu/docker-pgbouncer/tree/v1.25.2-p0).
- Review custom mounts and permissions. The image runs as uid/gid 70 and uses `/etc/pgbouncer/pgbouncer.ini` and `/etc/pgbouncer/userlist.txt`, not Bitnami paths. Generated configuration needs a writable directory; a mounted existing configuration/userlist is not regenerated from changed environment variables.
- Review custom TLS settings separately. Use `SERVER_TLS_SSLMODE` / `SERVER_TLS_CA_FILE` for backend verification and `CLIENT_TLS_SSLMODE` / `CLIENT_TLS_CERT_FILE` / `CLIENT_TLS_KEY_FILE` for frontend TLS. SCRAM authenticates clients but does not encrypt the connection.

To defer the image migration, explicitly retain the old `pgbouncer.image.repository` and `.tag`; this does not restore maintenance or security updates for that image.

## Upgrading to Chart 34.1.1

Chart `34.1.1` targets [Sentry 26.10.1](https://github.com/getsentry/self-hosted/releases/tag/26.10.1).

This is a security patch for the [eMudhra Intermediate CA compromise](https://emudhra.we-have-a-problem.com/): the 26.10.1 images ship updated CA bundles, so upgrade promptly. Upstream has no patched ClickHouse image yet (it waits on Altinity); since you run your own ClickHouse, update it once a patched image is available.

- With `sentry.features.enableUptime` on (feature-complete profile), uptime "Test Monitor" previews and assertion validation now work. The chart adds a `<release>-uptime-checker` Service on port `12345` (with `uptimeChecker.service.annotations`) and points Sentry's `UPTIME_REGIONS` at it. Before, Sentry skipped these calls: "Test Monitor" failed with an empty HTTP 400 and invalid assertions were saved. Scheduled checks were not affected. The uptime-checker listens on IPv4 only (`0.0.0.0`), so on IPv6-only clusters this API stays unreachable.
- Correction to the 34.0.0 notes: `disable_https=true` has no effect on a custom S3 endpoint, so vroom could not read profiles from S3-compatible stores (opening a profile or flamegraph returned 500). Put the scheme in the endpoint instead, for example `s3://profiles?region=us-east-1&endpoint=http://minio:9000&use_path_style=true`. The `file://` default is unaffected.
- The vroom image is now distroless (no shell; still uid/gid 1000). `kubectl exec ... sh` into vroom no longer works, and any custom `exec` probe or sidecar that relied on the vroom image's shell must change.
- Self-hosted also renamed its gRPC CA bundle env var to `GRPC_DEFAULT_SSL_ROOTS_FILE_PATH`, bumped Valkey, nginx, pgbouncer and SeaweedFS (and disabled SeaweedFS telemetry), and changed its backup script. Those do not apply to this chart (the chart never set the gRPC variable; the rest are subcharts / external services / Compose-only scripts).

## Upgrading to Chart 34.0.0

Chart `34.0.0` targets [Sentry 26.10.0](https://github.com/getsentry/self-hosted/releases/tag/26.10.0) and includes [26.9.0](https://github.com/getsentry/self-hosted/releases/tag/26.9.0). No self-hosted hard stop lies between 26.8.0 and 26.10.0.

### Breaking: ClickHouse 25.8 required

Snuba 26.10.0 refuses to run migrations against ClickHouse older than `25.8.16`. Upgrade your ClickHouse **before** upgrading the chart. Self-hosted and this chart's CI use `altinity/clickhouse-server:25.8.28.10001.altinitystable`. Snuba now talks to ClickHouse over HTTP only, so `externalClickhouse.httpPort` (default `8123`) must be reachable.

### Breaking: Sentry runs as non-root (uid/gid 999)

The sentry image no longer runs as root. Pods running it get a new default pod securityContext, `sentry.podSecurityContext` (`fsGroup: 999`, `fsGroupChangePolicy: OnRootMismatch`), so Kubernetes makes the filestore and replay PVCs writable for uid 999. Each component's own `securityContext` is merged over it.

- If your volume driver ignores `fsGroup` (many NFS/RWX setups), `chown -R 999:999` the filestore volume once before upgrading. This matches self-hosted's `ensure-sentry-data-ownership.sh`.
- If your platform forbids `fsGroup: 999` (e.g. OpenShift restricted SCC), set `sentry.podSecurityContext.fsGroup` and `.fsGroupChangePolicy` to `null` and give the volume an ownership that uid 999 can write.

### Breaking: vroom S3 bucket URL parameters

vroom's storage library renamed the S3 URL query parameters. If `vroom.persistence.bucketString` points at an S3-compatible store, replace `s3ForcePathStyle=true` with `use_path_style=true`, and drop `disableSSL=true` in favour of an `http://` scheme in `endpoint` (see 34.1.1). The `file://` default and plain `s3://bucket` / `gs://bucket` URLs are unaffected.

### Removed components

Remove any overrides for these keys from your values:

- `sentry.processSegments`: segments are processed by the `sentry.spans.process_segments.process_segment` task on the default TaskBroker (the `process-segments` consumer no longer exists in Sentry).
- `sentry.genericMetricsConsumer`, `snuba.genericMetricsCountersConsumer`, `snuba.subscriptionConsumerGenericMetricsCounters`, and the `generic-metrics-subscription-results` topic on the `products` TaskBroker: Sentry, Snuba and Relay no longer produce or consume generic metrics. If you fully override `sentry.taskBroker.brokers`, drop that topic yourself.

### Other

- Liveness and startup probes of Kafka consumers use `python3` instead of `sh`, because the snuba image no longer ships a shell.
- Removed generic-metrics and `buffered-segments-dlq` topics from `kafka.provisioning.topics`. Existing topics are not deleted. Optionally delete these leftover consumer groups as self-hosted does: `billing-metrics-consumer`, `snuba-gen-metrics-distributions-consumers`, `snuba-gen-metrics-gauges-consumers`, `snuba-gen-metrics-sets-consumers`.
- Removed the `organizations:incidents` feature flag, the `generic_metrics_*` Snuba storage sets, and Relay's `metrics_generic` topic mapping.
- Self-hosted also bumped Postgres (14 trixie, then 18), Valkey, Kafka, nginx and pgbouncer images, reworked its compose healthchecks, and changed SeaweedFS/profiles migrations. Those do not apply to this chart (subcharts / external services / Kubernetes probes).

## Upgrading to Chart 33.4.0

Chart `33.4.0` targets [Sentry 26.8.0](https://github.com/getsentry/self-hosted/releases/tag/26.8.0).

- Replay recordings are consumed by TaskBroker on the **ingest** broker (`ingest-replay-recordings` `raw` topic, `sentry.replays.tasks.process_replay_recording`). Leftover `sentry.ingestReplayRecordings` overrides are ignored. If you fully override `sentry.taskBroker.brokers`, add that topic yourself (same pattern as `profiles`).
- Dropped unused consumers: `sentry.billingMetricsConsumer`, Snuba generic-metrics gauges/sets/distributions (consumers and subscription schedulers). Counters stay (`snuba.genericMetricsCountersConsumer`, `snuba.subscriptionConsumerGenericMetricsCounters`).
- Per-broker `kafkaSessionTimeoutMs` defaults to `60000` (self-hosted `kafka_session_timeout_ms`).
- Sentry Kafka consumers default to `autoOffsetReset: earliest` and `noStrictOffsetReset: true` (self-hosted `--auto-offset-reset=earliest --no-strict-offset-reset`).
- Self-hosted compose also switched Redis to Valkey, lowered Kafka log retention to 3h, and added a SeaweedFS `weed mini` KEK migration. Those do not apply to this chart (Bitnami Redis / external Kafka / no `weed mini`).

## Upgrading to Chart 33.0.0

Chart `33.0.0` targets [Sentry 26.7.0](https://github.com/getsentry/self-hosted/releases/tag/26.7.0).

### Breaking: TaskBroker Kafka config

TaskBroker no longer uses legacy `TASKBROKER_KAFKA_TOPIC` / `TASKBROKER_KAFKA_CONSUMER_GROUP` env vars. Each `sentry.taskBroker.brokers[]` entry must provide `kafkaDeadletterTopic`, `kafkaRetryTopic`, and `kafkaTopics` (YAML config mounted into the broker). Cluster address/auth use `TASKBROKER_KAFKA_CLUSTERS__DEFAULT__*`.

**Before:**

```yaml
sentry:
  taskBroker:
    brokers:
      - name: default
        topic: taskworker
        consumerGroup: taskworker
```

**After:** see default `values.yaml` (`kafkaTopics`, including optional `raw` blocks for subscription results and profiles).

Hyphenated topic names require the YAML config file; they cannot be set via env vars. See the [taskbroker Kafka config migration guide](https://github.com/getsentry/taskbroker/blob/main/docs/kafka-config-migration.md).

### Breaking: Removed Sentry consumers (moved to TaskBroker raw mode)

These Deployments and related values keys are **removed**. Work is consumed by TaskBroker `raw` topics (products broker for subscription results; ingest broker for `profiles`):

- `sentry.subscriptionConsumerEvents`
- `sentry.subscriptionConsumerTransactions`
- `sentry.subscriptionConsumerMetrics`
- `sentry.subscriptionConsumerGenericMetrics`
- `sentry.subscriptionConsumerResultsEapItems`
- `sentry.ingestProfiles`

Remove any overrides for these keys from your values. Snuba subscription scheduler/executor Deployments (`snuba.subscriptionConsumer*`) are unchanged.

### Other

- Feature flags: workflow-engine UI and transactions→spans migration banners
- Kafka consumers default `maxPollIntervalMs: 300000` (parity with self-hosted `SENTRY_KAFKA_MAX_POLL_INTERVAL_MS`); set a consumer's `maxPollIntervalMs: null` to omit `--max-poll-interval-ms`
- When using ingress-nginx, set `nginx.ingress.kubernetes.io/proxy-read-timeout: "90"` (self-hosted nginx `proxy_read_timeout` bump)

## Upgrading to Chart 32.0.0

- **Rust Snuba consumer** is now enabled by default. Set `snuba.rustConsumer: false` to revert.
- Removed deprecated `distutils.strtobool` from `sentry.conf.py` template — mail TLS/SSL now uses `.lower() in ("true", "1", "yes")`.

## Upgrading to Chart 31.7.0

Chart `31.7.0` adds configuration for [Sentry 26.5.0](https://github.com/getsentry/self-hosted/releases/tag/26.5.0) that was not included when `appVersion` was bumped in `31.4.0`:

- **Launchpad taskworker** (default `feature-complete` profile): new `launchpad-taskworker` Deployment and `LAUNCHPAD_RPC_SHARED_SECRET` on Sentry pods.
- **Trace Metrics**: related `organizations:tracemetrics-*` feature flags are enabled in generated `sentry.conf.py`.

### Launchpad RPC shared secret

When Launchpad is enabled (`launchpadTaskWorker.enabled=true`, the default with `feature-complete`), the chart automatically creates a shared RPC secret (`<release-fullname>-launchpad-secret`) via a Helm hook on both install and upgrade. The secret is only created if it does not already exist, so existing secrets are preserved.

If you do not need Launchpad, set `launchpadTaskWorker.enabled=false`, or use the `errors-only` profile.

## Upgrading to Chart 31.x.x

> [!CAUTION]
> `31.0.0` has issues with Snuba migration, please skip this release and upgrade
> straight to `31.1.0` instead.

**Breaking change:** the insecure default Sentry admin password (`user.password: aaaa`) has been removed. When `user.create` is `true` (the default), you must now set **one** of:

- `user.existingSecret` (recommended): name of a Kubernetes Secret containing the admin password.
- `user.password`: plaintext password (not recommended for production).

If neither is set, `helm install` / `helm upgrade` will fail at template time with a clear error message instead of silently creating an admin account with a well-known password. Existing deployments that relied on the default must set one of the above before their next upgrade.

Example using an existing Secret:

```
kubectl create secret generic sentry-admin-password \
  --from-literal=admin-password='CHANGE_ME'

helm upgrade sentry sentry/sentry \
  --set user.existingSecret=sentry-admin-password
```

**Breaking change:** bash-script Kafka topic provisioning for external Kafka has been replaced with `segmentio/topicctl` ([#2157](https://github.com/sentry-kubernetes/charts/pull/2157)).

The `externalKafka.provisioning.image` block has been removed and replaced with `externalKafka.provisioning.topicctl`. Users who were using external Kafka provisioning must update their `values.yaml`:

**Before:**

```yaml
externalKafka:
  provisioning:
    image:
      repository: apache/kafka
      tag: "latest"
```

**After:**

```yaml
externalKafka:
  provisioning:
    topicctl:
      image:
        repository: segment/topicctl
        tag: "v2.0.2"
      clusterName: "sentry-kafka"
      environment: "default"
      region: "default"
      placementStrategy: "any"
```

## Upgrading to Chart 30.x.x

> [!CAUTION]
> `30.4.0` has issues with Snuba migration, please skip this release and upgrade
> straight to `31.1.0` instead.

**Breaking change:** HTTP health probe tuning for in-cluster traffic is no longer a single set of flat `probe*` values.

- **relay**, **sentry.web**, **vroom**: replace `probeFailureThreshold`, `probeInitialDelaySeconds`, `probePeriodSeconds`, `probeSuccessThreshold`, and `probeTimeoutSeconds` with nested **`livenessProbe`** and **`readinessProbe`** objects (each supports the same five fields). Defaults keep liveness tolerant and use a shorter readiness interval and lower failure threshold so pods leave Service endpoints sooner when the health HTTP endpoint fails.
- **snuba.api**: replace `probeInitialDelaySeconds`, `liveness.timeoutSeconds`, and `readiness.timeoutSeconds` with **`livenessProbe`** / **`readinessProbe`** blocks.
- **symbolicator.api**: replace `probeInitialDelaySeconds` with **`livenessProbe`** / **`readinessProbe`** blocks.
- **metrics**: if you relied on defaults, readiness is slightly stricter than liveness (`readinessProbe.periodSeconds` / `failureThreshold`); override under `metrics.readinessProbe` if needed.
- **GKE** `BackendConfig` health checks for relay/web still follow **liveness** timings (`*.livenessProbe.*`), not readiness.

See `charts/sentry/README.md` (Configuration) and `values.yaml` for the exact structure.

## Upgrading to Chart 29.x.x

- Routing is now **opt-in**: all routing options are **disabled by default**. Choose and enable **exactly one** of `ingress.enabled`, `route.main.enabled`, `traefikIngressRoute.enabled`, or `nginx.enabled`.
- When you use Kubernetes Ingress / Gateway API / Traefik, traffic is routed directly to `web`/`relay` to avoid an extra proxy hop and improve throughput.
- Optional in-cluster NGINX service support is available via the CloudPirates `nginx` chart dependency. Enable it with `nginx.enabled=true` when you need a single service endpoint or nginx-specific routing snippets. Do not run another router in front of it.

Migration guidance:

- If you **do not** want an in-cluster nginx proxy, keep `nginx.enabled=false` and enable exactly one of `ingress.enabled`, `route.main.enabled`, or `traefikIngressRoute.enabled`.
- If you **do** want an in-cluster nginx proxy, set `nginx.enabled=true` and keep `ingress.enabled`, `route.main.enabled`, and `traefikIngressRoute.enabled` disabled. Expose the `*-nginx` service directly (for example with `nginx.service.type=LoadBalancer`).
- `ingress.alb.httpRedirect` was removed. For ALB HTTP→HTTPS redirect, set `alb.ingress.kubernetes.io/listen-ports` and `alb.ingress.kubernetes.io/ssl-redirect` in `ingress.annotations`.
- Ingress templates now assume the stable `networking.k8s.io/v1` API.
- Subpath routing options were removed (`route.main.path`, `traefikIngressRoute.path`); Sentry must be served at `/`.
- If you previously relied on `nginx.extraLocationSnippet`, either keep using it with `nginx.enabled=true` or move the logic to ingress/controller configuration (annotations, controller ConfigMap) or dedicated routing objects via `extraManifests`.

Nginx Ingress, Traefik Ingress, GCE and AWS ALB are currently supported, pull requests for other controllers are welcome!

Routing changes: see the [routing section](charts/sentry/README.md#routing) for the supported modes and configuration details.

### External ClickHouse

Removed bundled ClickHouse. Use an external ClickHouse deployment and follow the [External ClickHouse guide](charts/sentry/docs/external-clickhouse.md).

### Memcached chart switch

This release replaces the Bitnami Memcached dependency with the CloudPirates Memcached chart (`oci://registry-1.docker.io/cloudpirates/memcached`). Values have changed accordingly:

- `memcached.args` and `memcached.extraEnvVarsCM` were removed.
- `memcached.memoryLimit` is now `memcached.config.memoryLimit` (value in MB).
- `memcached.maxItemSize` must be configured via `memcached.config.extraArgs` using the `-I` flag.

Example:

```yaml
memcached:
  config:
    memoryLimit: 2048
    extraArgs:
      - "-I"
      - "26214400"
```

## Upgrading to Chart 28.x.x

### Storage Configuration Changes

This release introduces significant changes to how Sentry handles storage for `nodestore` (raw events) and `profiling`. We strongly recommend using an external S3-compatible storage provider (e.g., AWS S3, Google Cloud Storage, MinIO) for these components to ensure performance and scalability, however, `nodestore` can be very write heavy (if you have tons of throughput), so take this into consideration (cloud bills).

- **Nodestore**: You can now configure S3-based node storage via `nodestore.s3`.
- **Profiles**: The `filestore.profiles` section now supports an S3 backend. Using the `filesystem` backend is discouraged for production environments.

If you require a self-hosted S3-compatible storage solution, we recommend [SeaweedFS](https://github.com/seaweedfs/seaweedfs/tree/master/k8s/charts/seaweedfs), which can be deployed using its official Helm chart.

### Clickhouse

This release necessitates ClickHouse features introduced in v24.8. As this chart will henceforth require users to manage their own services, the bundled ClickHouse version is no longer compatible. You must provision your own cluster and migrate your data from the old one prior to upgrading. We recommend using the Altinity Kubernetes Operator: https://altinity.com/kubernetes-operator/

### RabbitMQ Removed

The RabbitMQ dependency has been removed in favor of a new task broker architecture. Please review the `taskBroker` and `taskWorker` sections in `values.yaml`.

## Upgrading from 26.x.x Version of This Chart to 27.x.x

Make sure to upgrade to chart version 26.22.0 before upgrading to 27.x.x. There is a hard stop on the Sentry version.

## Upgrading from 25.x.x Version of This Chart to 26.x.x

Make sure to upgrade to chart version 25.20.0 (Sentry 24.8.0) before upgrading to 26.x.x.

## Upgrading from 23.x.x Version of This Chart to 24.x.x/25.x.x

Make sure to revert the changes on Clickhouse replica counts if the change doesn't suit you.

## Upgrading from 22.x.x Version of This Chart to 23.x.x

This version introduces changes to definitions of ingest-consumers and workers. These changes allow to balance
ingestion pipeline with more granularity.

### Major Changes

- **Ingest consumers**: Templates for Deployment and HPA manifests are now separate for ingest-consumer-events,
  ingest-consumer-attachments, and ingest-consumer-transactions.
- **Workers**: Templates for two additional worker Deployments added, each of them with its own HPA. By default, they're
  configured for error- and transaction-related tasks processing, but queues to consume can be redefined for both.

### Migration Guide

Since labels are immutable in Kubernetes Deployments, `helm upgrade --force` should be used to recreate ingest-consumer Deployments.
As an alternative, existing ingest-consumer Deployments can be removed manually with `kubectl delete` before upgrading the Helm release.

## Upgrading from 21.x.x Version of This Chart to 22.x.x

This version introduces a significant change by dropping support for Kafka Zookeeper and transitioning to Kafka Kraft
mode. This change requires action on your part to ensure a smooth upgrade.

### Major Changes

- **Kafka Upgrade**: We have upgraded from Kafka `23.0.7` to `27.1.2`. This involves moving from Zookeeper to Kraft,
  requiring a fresh setup of Kafka.

### Migration Guide

1. **Backup Your Data**: Ensure all your data is backed up before starting the migration process.
2. **Retrieve the Cluster ID from Zookeeper** by executing:

   ```shell
   kubectl exec -it <your-zookeeper-pod> -- zkCli.sh get /cluster/id
   ```

3. **Deploy at least one Kraft controller-only** in your deployment with `zookeeperMigrationMode=true`. The Kraft
   controllers will migrate the data from your Kafka ZkBroker to Kraft mode.

   To do this, add the following values to your Zookeeper deployment when upgrading:

   ```yaml
   controller:
     replicaCount: 1
     controllerOnly: true
     zookeeperMigrationMode: true
   broker:
     zookeeperMigrationMode: true
   kraft:
     enabled: true
     clusterId: "<your_cluster_id>"
   ```

4. **Wait until all brokers are ready.** You should see the following log in the broker logs:

   ```shell
   INFO [KafkaServer id=100] Finished catching up on KRaft metadata log, requesting that the KRaft controller unfence this broker (kafka.server.KafkaServer)
   INFO [BrokerLifecycleManager id=100 isZkBroker=true] The broker has been unfenced. Transitioning from RECOVERY to RUNNING. (kafka.server.BrokerLifecycleManager)
   ```

   In the controllers, the following message should show up:

   ```shell
   Transitioning ZK migration state from PRE_MIGRATION to MIGRATION (org.apache.kafka.controller.FeatureControlManager)
   ```

5. **Once all brokers have been successfully migrated,** set **`broker.zookeeperMigrationMode=false`** to fully migrate them.

   ```yaml
   broker:
     zookeeperMigrationMode: false
   ```

6. **To conclude the migration**, switch off migration mode on controllers and stop Zookeeper:

   ```yaml
   controller:
     zookeeperMigrationMode: false
   zookeeper:
     enabled: false
   ```

   After the migration is complete, you should see the following message in your controllers:

   ```shell
   [2023-07-13 13:07:45,226] INFO [QuorumController id=1] Transitioning ZK migration state from MIGRATION to POST_MIGRATION (org.apache.kafka.controller.FeatureControlManager)
   ```

7. **(Optional)** If you would like to switch to a non-dedicated cluster, set **`controller.controllerOnly=false`**. This will cause controller-only nodes to switch to controller+broker nodes.

   At this point, you could manually decommission broker-only nodes by reassigning its partitions to controller-eligible nodes.

   For more information about decommissioning a Kafka broker, check the official documentation.

## Upgrading from 20.x.x version of this Chart to 21.x.x

Bumped dependencies:

- memcached > 6.5.9
- kafka > 23.0.7 - This is a major update, but only kafka version is updated. See [bitnami charts' update note](https://github.com/bitnami/charts/tree/main/bitnami/kafka#to-2300)
- clickhouse > 3.7.0 - Supports `priorityClassName` and `max_suspicious_broken_parts` config.
- zookeeper > 11.4.11 - 2 Major updates from v9 to v11. See [To v10 upgrade notes](https://github.com/bitnami/charts/tree/main/bitnami/zookeeper#to-1000) and [To v11 upgrade notes](https://github.com/bitnami/charts/tree/main/bitnami/zookeeper#to-1100)
- rabbitmq > 11.16.2

## Upgrading from 19.x.x version of this Chart to 20.x.x

Bumped dependencies:

- kafka > 22.1.3 - now supports Kraft. Note that the upgrade is breaking and that you have to start a new Kafka from scratch to use it.

Example:

```yaml
kafka:
  zookeeper:
    enabled: false
  kraft:
    enabled: true
```

## Upgrading from 18.x.x version of this Chart to 19.x.x

Chart dependencies have been upgraded because of Sentry requirements.
Changes:

- The minimum required version of PostgreSQL is 14.5 (works with 15.x too)

Bumped dependencies:

- postgresql > 12.5.1 - latest version of chart with postgres 15

## Upgrading from 17.x.x version of this Chart to 18.x.x

If Kafka is complaining about unknown or missing topic, please connect to `kafka-0` and run

```shell
/opt/bitnami/kafka/bin/kafka-topics.sh --create --topic ingest-replay-recordings --bootstrap-server localhost:9092
```

## Upgrading from 16.x.x version of this Chart to 17.x.x

Sentry version from 22.10.0 onwards should be using chart 17.x.x

- post process forwarder events and transactions topics are split in Sentry 22.10.0

You can delete the deployment "sentry-post-process-forward" as it's no longer needed.

`sentry-worker` may fail to start by [#774](https://github.com/sentry-kubernetes/charts/issues/774).
If you encountered this issue, please reset `counters-0`, `triggers-0` queues.

## Upgrading from 15.x.x version of this Chart to 16.x.x

`system.secret-key` is removed

See https://github.com/sentry-kubernetes/charts/tree/develop/sentry#sentry-secret-key

## Upgrading from 14.x.x version of this Chart to 15.x.x

Chart dependencies have been upgraded because of bitnami charts removal.
Changes:

- `nginx.service.port: 80` > `nginx.service.ports.http: 80`
- `kafka.service.port` > `kafka.service.ports.client`

Bumped dependencies:

- redis > 16.12.1 - latest version of chart
- kafka > 16.3.2 - chart aligned with zookeeper dependency, upgraded Kafka to 3.11
- rabbit > 8.32.2 - latest 3.9.\* image version of chart
- postgresql > 10.16.2 - latest version of chart with postgres 11
- nginx > 12.0.4 - latest version of chart

## Upgrading from 13.x.x version of this Chart to 14.0.0

ClickHouse was reconfigured with sharding and replication in mind. If you are using external ClickHouse, you don't need to do anything.

**WARNING**: You will lose current event data<br>
Otherwise, you should delete the old ClickHouse volumes in order to upgrade to this version.

## Upgrading from 12.x.x version of this Chart to 13.0.0

The service annotations have been moved from the `service` section to the respective service's service sub-section. So what was:

```yaml
service:
  annotations:
    alb.ingress.kubernetes.io/healthcheck-path: /_health/
    alb.ingress.kubernetes.io/healthcheck-port: traffic-port
```

will now be set per service:

```yaml
sentry:
  web:
    service:
      annotations:
        alb.ingress.kubernetes.io/healthcheck-path: /_health/
        alb.ingress.kubernetes.io/healthcheck-port: traffic-port

relay:
  service:
    annotations:
      alb.ingress.kubernetes.io/healthcheck-path: /api/relay/healthcheck/ready/
      alb.ingress.kubernetes.io/healthcheck-port: traffic-port
```

## Upgrading from 10.x.x version of this Chart to 11.0.0

If you were using ClickHouse Tabix externally, we disabled it by default.

## Upgrading from 9.x.x version of this Chart to 10.0.0

If you were using ClickHouse ImagePullSecrets, [we unified](https://github.com/sentry-kubernetes/charts/commit/573ca29d03bf2c044004c1aa387f652a36ada23a) the way it's used.

## Upgrading from 8.x.x version of this Chart to 9.0.0

To simplify first-time installations, the backup value on ClickHouse has been changed to false.

`clickhouse.clickhouse.configmap.remote_servers.replica.backup`

## Upgrading from 7.x.x version of this Chart to 8.0.0

- the default value of `features.orgSubdomains` is now "false"

## Upgrading from 6.x.x version of this Chart to 7.0.0

- the default mode of relay is now "proxy". You can change it through the `values.yaml` file
- we removed the `githubSso` variable for the OAuth GitHub configuration. It was using the old environment variable, that doesn't work with Sentry anymore. Just use the common `github.xxxx` configuration for both OAuth & the application integration.

## Upgrading from 5.x.x version of this Chart to 6.0.0

- The `sentry.configYml` value is now in a real YAML format
- If you were previously using `relay.asHook`, the value is now `asHook`

## Upgrading from 4.x.x version of this Chart to 5.0.0

As Relay is now part of this chart, you need to make sure you enable either Nginx or the Ingress. Please read the next paragraph for more information.

If you are using an ingress gateway (like Istio), you have to change your inbound path from `sentry-web` to `nginx`.

## NGINX and/or Ingress

By default, NGINX is enabled to allow sending the incoming requests to [Sentry Relay](https://getsentry.github.io/relay/) or the Django backend depending on the path. When Sentry is meant to be exposed outside of the Kubernetes cluster, it is recommended to disable NGINX and let the Ingress do the same. It's recommended to go with the go-to Ingress Controller, [NGINX Ingress](https://kubernetes.github.io/ingress-nginx/), but others should work as well.

Note: if you are using NGINX Ingress, please set this annotation on your ingress: `nginx.ingress.kubernetes.io/use-regex: "true"`.
If you are using `additionalHostNames`, the `nginx.ingress.kubernetes.io/upstream-vhost` annotation might also come in handy.
It sets the `Host` header to the value you provide to avoid CSRF issues.

### Letsencrypt on NGINX Ingress Controller

```yaml
nginx:
  ingress:
    annotations:
      cert-manager.io/cluster-issuer: "letsencrypt-prod"
    enabled: true
    hostname: fqdn
    ingressClassName: "nginx"
    tls: true
```

## ClickHouse warning

Snuba only supports a UTC timezone for ClickHouse. Please keep the initial value!

## Upgrading from 3.1.0 version of this Chart to 4.0.0

Following Helm Chart best practices, the new version introduces some breaking changes. All configuration for external
resources moved to separate config branches: `externalClickhouse`, `externalKafka`, `externalRedis`, `externalPostgresql`.

Here is a mapping table of old values and new values:

| Before                          | After                         |
| ------------------------------- | ----------------------------- |
| `postgresql.postgresqlHost`     | `externalPostgresql.host`     |
| `postgresql.postgresqlPort`     | `externalPostgresql.port`     |
| `postgresql.postgresqlUsername` | `externalPostgresql.username` |
| `postgresql.postgresqlPassword` | `externalPostgresql.password` |
| `postgresql.postgresqlDatabase` | `externalPostgresql.database` |
| `postgresql.postgresSslMode`    | `externalPostgresql.sslMode`  |
| `redis.host`                    | `externalRedis.host`          |
| `redis.port`                    | `externalRedis.port`          |
| `redis.password`                | `externalRedis.password`      |

## Upgrading from deprecated 9.0 -> 10.0 Chart

As this chart runs in Helm 3 and also tries its best to follow on from the original Sentry chart. There are some steps that need to be taken in order to correctly upgrade.

From the previous upgrade, make sure to get the following from your previous installation:

- Redis Password (If Redis auth was enabled)
- PostgreSQL Password
  Both should be in the `secrets` of your original 9.0 release. Make a note of both of these values.

#### Upgrade Steps

Due to an issue where transferring from Helm 2 to 3. StatefulSets that use the following: `heritage: {{ .Release.Service }}` in the metadata field will error out with a `Forbidden` error during the upgrade. The only workaround is to delete the existing StatefulSets (Don't worry, PVC will be retained):

> `kubectl delete --all sts -n <Sentry Namespace>`

Once the StatefulSets are deleted. Next steps is to convert the Helm release from version 2 to 3 using the Helm 3 plugin:

> `helm3 2to3 convert <Sentry Release Name>`

Finally, it's just a case of upgrading and ensuring the correct params are used:

If Redis auth enabled:

> `helm upgrade -n <Sentry namespace> <Sentry Release> . --set redis.usePassword=true --set redis.password=<Redis Password> --set postgresql.postgresqlPassword=<Postgresql Password>`

If Redis auth is disabled:

> `helm upgrade -n <Sentry namespace> <Sentry Release> . --set postgresql.postgresqlPassword=<Postgresql Password>`

Please also follow the steps for Major version 3 to 4 migration
