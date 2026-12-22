# Stacks, state and secrets

## One stack or several

- **One file and one stack** for services that ship together. **A stack each** for services that must roll out alone.
  Keep the layout the project has.
- **Never deploy two partial files to the same stack with pruning:** each deployment removes the services the other one
  added. Give every independent file its own stack name.
- A base file with overrides: check the merged result (`docker stack config` with all files in order), and do not
  interpolate a rendered file a second time.
- `depends_on` does not order stacks. Order them with a readiness check or a completion gate.
- Services that share an image use **one tested image**, passed on by digest: two builds of the same source do not give
  the same digest.
- A deployment of several targets is not atomic: record which ones succeeded. Do not cancel the others in the middle of
  an update.
- Replacing a combined stack by separate ones needs a cut-over plan: consumers and writers that run twice, state, and
  the order of a rollback.

## Migrations

**A migration runs once per deployment, behind a gate that waits for its success, before the services that need the
schema.** Never in a matrix, never from each service or replica. A rollback of the service does not roll back the schema,
storage or changes elsewhere.

## Hosts and state

- A runner's name does not say where a service runs, and a role such as `worker` can match several hosts: read the
  labels and the running tasks.
- A task that moves to another host does not take its local volume with it.
- Write into the project's deployment notes: owner, placement, networks and ports, who owns each volume and how it is
  restored, secret names and their readers. Mark what you observed (with the time) and what is only configured. No
  access means "not verified".

## Secrets

- **A secret has no default:** `${X_PASSWORD:?message}` or a mounted `*_FILE`. `.env.example` leaves it blank.
- **A name that ends in `_FILE` reads nothing by itself:** the application or its wrapper must open the file. Check that
  the runtime user can read it and that the service stops when it is missing.
- **Swarm secrets do not work in plain Compose.** Compose mounts files, with other permissions. Test the one you use.
- **Rotate with a new version** (`<purpose>_${RUN_ENV}_v2`) under the same mount path. Keep the old one until its removal
  is authorized.
- **No credentials in build arguments or image layers:** use a build secret mount. Build, registry, CI and runtime
  credentials are different ones; two jobs on one runner do not share a login file.
- **Print no values:** no dump of the environment or of a login file, no secret in an answer, no `set -x` near a
  credential. Test with dummy values.
- Use the platform's own way to deliver secrets; do not add a second one.
