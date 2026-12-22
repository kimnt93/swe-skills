# Deploying Dagster

- **Two processes, one image**: `dagster-webserver` (UI and GraphQL, port 3000) and `dagster-daemon` (schedules,
  sensors, run queue). Without the daemon nothing is scheduled and the metrics sensor never runs. Template:
  `Dockerfile`, `docker-compose.yaml` (local), `dagster.yaml`, `workspace.yaml`.
- **Storage**: a PostgreSQL database for Dagster itself (`dagster.yaml` `storage.postgres`), separate from the data;
  back it up.
- **Run launching**: the default launcher runs each run as a subprocess of the daemon (fine for one host). Use
  `DockerRunLauncher` or a per-run container when runs need isolation or different dependencies.
- **Run coordinator**: `QueuedRunCoordinator` with `max_concurrent_runs` (4 here); add tag concurrency limits for shared
  resources such as the source database.
- **Swarm / routing**: the webserver is behind Traefik with auth in front (it has no login of its own); the daemon has
  no port. Compose, labels, secrets and resources: the `deployment-setup` skill. Secrets as files (`*_FILE`), never in
  `dagster.yaml`.
- **Volumes**: the asset output directory, and `DAGSTER_HOME` when the storage is not PostgreSQL.
- **Upgrades**: stop the daemon, `dagster instance migrate`, start. Pin `dagster` in `pyproject.toml`.
