---
name: deployment-setup
description: "Write, review or fix a service's deployment files: Dockerfile, docker-compose, Swarm stack, Traefik labels, networks, env files, secrets, health checks, rollback, the CI deploy workflow. Templates and a checker."
metadata:
  group: platform
  summary: "Dockerfile, Swarm and local compose, Traefik labels, secrets and CI callers"
  version: "1.1"
---

# Deployment setup

Write or review the files that take a service from source to a running Swarm or Compose deployment. Names, hosts,
networks and workflow inputs come from the project; the templates use placeholders such as `example-api` that you
replace.

## 1. Find out what the project has

Read its agents file, deployment notes, Dockerfile, Compose files, workflows, `deploy/*.env` and the platform's
documentation ([sources](references/sources.md)). **The project's conventions win over the templates.** Find:

- the environments and what starts each one (often staging on `main`, production on a release);
- the reusable deploy workflow and its **current** inputs: read the workflow;
- which services go through the proxy, the proxy's network and entry points, the host name's shape, the list of router
  names if there is one;
- where a service may run: labels, networks, storage, from the inventory and read-only checks, never from a runner's
  name;
- plain Compose or Swarm, one image or several, one stack or several
  ([stacks, state and secrets](references/stacks-and-secrets.md)).

No deployment files yet: copy the closest template from [assets/templates](assets/templates), never another project's
values.

## 2. Write the files

| File | Read | Template in `assets/templates/` |
|---|---|---|
| `Dockerfile` | [dockerfile](references/dockerfile.md) | `Dockerfile.{go,python,node,rust}`; web apps `Dockerfile.nextjs`, or `Dockerfile.vite` with `nginx.spa.conf` |
| `docker-compose.yaml`, what Swarm runs | [swarm-compose](references/swarm-compose.md) | `docker-compose.yaml` |
| Traefik labels | [traefik-labels](references/traefik-labels.md) | in `docker-compose.yaml` |
| `docker-compose.local.yaml` | the last part of [swarm-compose](references/swarm-compose.md) | `docker-compose.local.yaml` |
| `deploy/<plane>.env` | [swarm-compose](references/swarm-compose.md), "Environment" | `deploy/*.env` |
| `.github/workflows/*.yml` | [ci-workflows](references/ci-workflows.md) | `workflows/*.yml` |
| PostgreSQL, Redis, ClickHouse, Kafka, S3: variables and the start-up gate | [infra-health](references/infra-health.md) | the `x-<infra>` blocks, `scripts/health.sh`, `docker-compose.infra.local.yaml` |
| secrets, several services or stacks, migrations | [stacks-and-secrets](references/stacks-and-secrets.md) | in `docker-compose.yaml` |

## House rules

- **The API contract** ([api-contract](../api-contract/SKILL.md)) for every HTTP service: port `3000` everywhere
  (`PORT`, `EXPOSE`, Traefik), host `{service_name}.{env_name}.{host}` (`orders-api.stg.@DOMAIN@`) from `SERVICE_NAME`
  and `RUN_ENV`, `ENV_NAME: ${RUN_ENV}` set, the health check on `/healthz`, one router for `/docs` and `/v1`.
- **One service name** for the Compose service, `SERVICE_NAME`, `OTEL_SERVICE_NAME`, the network alias, the router and
  the logs, metrics and traces.
- **Fail closed:** `${VAR:?message}` for every value whose absence would deploy to the wrong place. Networks, secrets,
  routers and volumes of one environment carry `${RUN_ENV}`.
- **An immutable image** from a variable (`${APP_IMAGE:?}`), never `latest`.
- **Every Swarm service** has a log cap, CPU and memory limits, a health check, `stop_grace_period`, and restart, update
  and rollback policies.
- **A service with infrastructure waits for it:** `health.sh --wait` and `HEALTH_DEPS`, so it does not start, fail and
  restart until its database is up.
- **Passwords and keys are required and have no default.** A secret goes only to the services that read it. Commit
  names, never values.
- **Only a routed service has Traefik labels**, under `deploy.labels`. The others join only the networks they need.
  Never publish a database or admin port to make a check easier.
- **A stateful or single-writer service** runs one replica and stops before it starts, unless overlap is proven safe.

## 3. Verify

In commands, `<this skill>` is the folder of this `SKILL.md`. For every changed file and every environment:

```bash
python3 <this skill>/scripts/check_deploy.py docker-compose.yaml --env-file deploy/stg.env \
  --set RUN_ENV=stg --set APP_IMAGE=example.invalid/app@sha256:$(printf '0%.0s' {1..64})
docker stack config -c docker-compose.yaml   # with the same dummy variables
```

The checker finds breaks of the rules above (its `--help` lists them) but does not prove that Swarm accepts the file;
the second command does. By hand: the workflow's syntax and inputs, one image variable per built component, the secrets'
names, placement labels, the migration's gate. Build the image and run it as its final user. Run `health.sh` against
real or local infrastructure, also with one dependency down and with a password missing.

**After an authorized rollout** check the revision and the image digest, the running tasks, that the update completed,
the route (right host, unknown host, backend down) and that the application answers. Say what you checked and what is
missing; never claim a rollout you did not verify.

**What you may do:** a setup request covers the repository's files and local checks. A staging deploy through the
project's normal pipeline needs no further question, within the project's own deploy rules. Do any other rollout only
when the user authorized that target ([the asking rule](../principles/references/never-block-on-the-human.md)). Before
any deploy, read and obey the project's [business rules](../principles/references/business-rules.md).

## The languages

Go with Kafka needs `CGO_ENABLED=1` and `libstdc++` in the runtime image. Rust with `rdkafka` needs `cmake` in the build
stage. A maturin package builds its wheel in a stage with Rust and Python and installs it into a slim runtime. In a
Dockerfile split a `RUN` chain with `\`, one command per line. The code comes from [go-code](../go-code/SKILL.md),
[py-code](../py-code/SKILL.md), [rust-code](../rust-code/SKILL.md) and `ts-code`; migrations from
[db-migrations](../db-migrations/SKILL.md).
