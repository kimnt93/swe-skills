# deployment-setup

You get the files that take a service from its code to a running deployment: Dockerfile, Compose and Swarm files, proxy labels, settings and CI workflows.

**Use it when:** a service needs these files, or they have to be changed or reviewed. The port, address and health page that they expect are in `api-contract`; a change of the database schema is `db-migrations`.

**Ask for it like this:** "Write the Dockerfile and the Swarm stack for this service" or "Review the Traefik labels and secrets in our Compose file", or run `/swe:deployment-setup`.

**In this folder:**
- `scripts/check_deploy.py`: fills a Compose file with dummy values and lists what breaks the rules.
- `references/`: images, Swarm, proxy, secrets, CI and databases. `assets/templates`: files to copy for Go, Python, Node, Rust and web apps.
