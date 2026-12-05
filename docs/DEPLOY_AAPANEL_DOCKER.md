# Docker deployment through aaPanel

Use this controller for an existing Docker Compose installation. The systemd
controller described in `DEPLOY_AAPANEL_OTOMATIS.md` manages a different runtime.
Installing repository files alone does not enable automatic deployment.

## Release behavior

After a push to `staging`, CI checks the backend, frontend, dependencies, Docker
application startup, and a real Docker deployment/rollback on a disposable stack.
Only then can the existing guarded SSH workflow deliver the tested commit.
The environment remains `aapanel-production`, deployment is serialized, and
superseded staging commits are skipped. CI still tests other branches and pull
requests, but they cannot deploy to this server. This selects a branch for the
existing installation; it does not create a separate staging server or database.

The GitHub environment `aapanel-production` must permit the `staging` branch in
its deployment branch policies. Keep its existing deployment secrets. Updating
the workflows locally does not switch a running installation: commit and push
the reviewed branch before expecting its successful CI run to deploy.

When moving an existing server from `main`, first turn
`AAPANEL_DEPLOY_ENABLED=false`, change the environment's selected deployment
branches to **only `staging`**, then push the reviewed `staging` branch. Re-enable
the switch and run CI on `staging`. Restricting the environment also blocks old
workflows still stored on `main`; changing only the workflow on the new branch
does not modify the workflow file on another branch. Do not dispatch an old
`main` run to activate this change.

The Docker controller accepts `status`, `upload <commit>`,
`upload-images <commit> <image-sha256>` and `deploy-images <commit> <source-sha256> <image-sha256>`.
Its protocol is `prebuilt-v1`; the previous server-build command is rejected.
The source uses the bounded, allowlisted archive format of the systemd controller.
The application checkout is never reset or cleaned.

Before changing running services, the controller:

1. Checks that the configured containers belong to the expected Compose project
   and are healthy. Configuration in the frozen Compose file must match their
   effective environment.
2. Requires the running backend to match the live database schema, and validates
   that the release has the same schema or a straight forward migration chain.
   Application bootstrap is not run during automatic deployment.
3. Imports the exact backend and edge images built and tested on GitHub, delivered
   through the existing pinned SSH connection. No registry credential is needed.
   Image IDs, commit/schema labels, platform, archive members, checksums and sizes
   are validated. No build, dependency installation or compilation runs on the server.
4. Creates a private PostgreSQL custom-format backup and verifies its table of
   contents with `pg_restore --list`. A successful archive check is not a full
   restore rehearsal; rehearse restoration separately before the first cutover.
5. Checks protected-file hashes and unrelated container IDs again.

Activation runs Compose with `--no-start --no-deps --no-build` for `backend edge`
only, then explicitly starts the configured backend and edge container names.
This avoids leaving edge in `Created` while Compose waits for a backend dependency;
the controller checks health and public readiness after both starts and network restoration.
Existing network memberships attached manually to those containers are restored
after recreation and rollback. The controller connects only to the previously
recorded network IDs; it does not create networks or add new memberships.
PostgreSQL, existing secret volumes, reference applications and other projects
are outside the activation command. Health failure restores the previous image
IDs after restoring the previous schema when a migration was applied.
A database restore is never automatic.

After activation, storage mounts, published ports, network IDs and effective
environment and restart policies must match the previous containers. All three
main services must use `unless-stopped` before deployment can proceed. Protected files and unrelated
container IDs must remain unchanged. A failure triggers application rollback.
The previous Compose document, candidate document, backup and successful release
state stay on the server with private permissions. They may contain credentials
and must never be uploaded as CI artifacts.

These Compose documents are resolved JSON with literal dollars escaped once.
Read them directly and undo that escaping once in memory; escape once when saving.
Do not pass an already frozen document through `docker compose config` and then
escape its output again: Compose already escapes dollars for re-use as input.
Repeating both operations doubles dormant service commands with every release.
The controller rejects frozen JSON larger than 2 MiB before reading it or touching
the running services.

Success also requires valid HTTPS responses through the configured public domain:
`/ready`, `/login`, and `/release-version.json` containing the new commit. An
unreachable domain, wrong release marker, or unhealthy container triggers rollback.
The public domain must already work before a release can start. Certificate checks
are never disabled. A private `probe_ca` file is available for isolated CI certificates.

Uploads/imports require at least 4 GiB free disk and 1 GiB available RAM. Imports
also reserve twice the expanded archive size plus 2 GiB. Compressed image archives
are limited to 512 MiB and expanded content to 2 GiB. Imports still consume disk
I/O and CPU; these safeguards reduce load rather than guarantee uninterrupted service.

## Installation prerequisites

Before enabling the workflow, record the actual project name, container names,
database role/name, mounts, ports, network IDs and image IDs. Review configuration
drift between the checkout and running containers. Do not resolve that drift by
blindly applying the checkout's Compose file.

Create a root-owned deployment directory outside the application checkout with
`shared/backups`, `incoming`, and `releases`. Its directories must not be writable
by other users. Create an empty root-owned `shared/hub.env` marker with mode `0600`.
It contains no application credentials; actual secrets remain in existing volumes.

Store a reviewed, fully resolved baseline Compose JSON in `shared/baseline.json`
with mode `0600`. Its backend/edge settings must describe the running containers.
Keep the original project, volume names, network names, bind paths and loopback
ports. Resolving Compose may include secrets: capture stdout directly to a private
file and do not print it or attach it to an issue.

Install `deploy.py`, `docker_deploy.py`, and `image_archive.py` together in a root-owned directory
outside the releases. Use a root-owned mode-`0600` configuration based on
`deploy/aapanel/docker.example.json`. Adapt every path and container identifier.
Protect the existing environment, Compose file, and secret-volume environment
file using `protected_files`.

Use a dedicated SSH key restricted to a root-owned forced-command wrapper that
invokes the installed Docker controller with its fixed configuration path.
Disable PTY, port forwarding, agent forwarding, X11 forwarding, and user RC for
that key. Do not grant an unrestricted shell or membership of the Docker group.
Review this persistent server access before adding the key.

Configure the existing GitHub environment secrets `AAPANEL_SSH_HOST`,
`AAPANEL_SSH_USER`, `AAPANEL_SSH_PRIVATE_KEY`, and `AAPANEL_SSH_KNOWN_HOSTS`.
Pin the host key verified through the existing authenticated panel session;
do not disable SSH host verification. Set the optional `AAPANEL_SSH_PORT` variable
if needed. Keep `AAPANEL_DEPLOY_ENABLED` unset until the first cutover and recovery
checks succeed.

### One-time transition from server builds

Keep `AAPANEL_DEPLOY_ENABLED=false` throughout preparation. Preserve the installed
controller/configuration before replacing any files. Set and verify
`restart: unless-stopped` for backend, edge and PostgreSQL in both the live runtime
and the server-owned Compose document. Do not change one-shot init/ready services.

Run the reviewed `prepare_prebuilt.py CONFIG_PATH HTTPS_ORIGIN` as the operator,
not through the deployment key. It makes a private backup, copies existing Nginx
configuration, certificates and cached assets **within the server**, and recreates
only the edge using its existing image. The copied paths are mounted read-only:
`shared/edge-config/nginx.conf`, `shared/edge-config/certs`, and
`shared/frontend-assets`. It checks the public site, unchanged backend/database
and other container IDs, and all original protected-file hashes. Failure restores
the previous edge configuration. No private server image or TLS material goes to CI.

Check that the restricted key reports protocol `prebuilt-v1`. Only enable automatic
deployment after the isolated Docker integration job and the first controlled
prebuilt deployment succeed. The installed controller is deliberately server-owned;
pushing repository changes does not replace this privileged controller automatically.

## First cutover and later schema changes

An installation on an older schema intentionally cannot deploy automatically.
Review the pending migrations and rehearse the complete upgrade and restore on
an isolated server-local database copy, keeping credentials and copied records
off CI. Check preservation of existing accounts, connector settings and secrets.

The first cutover requires a controlled maintenance window: stop Hub writes,
take and restore-test a fresh backup, apply the reviewed migrations, activate the
reviewed images, and verify readiness and existing functionality before reopening
traffic. Do not restart schema-incompatible old code or restore a database after
new production writes. Establish the successful image/schema baseline first.

Once that baseline is established, later releases deploy automatically, including
schema changes that are a straight forward upgrade (see below). This does not change a development-mode installation into a
production-safe one: use the production requirements in `DEPLOY.md`, including
authenticated shared Redis and the appropriate egress policy.

### Edge proxy and backend restarts

The edge must look the backend up on each request, or a backend that restarts with a new container
address leaves the site answering 502 until nginx reloads. In the server-owned
`shared/edge-config/nginx.conf`, inside the `server` block, add
`resolver 127.0.0.11 valid=10s ipv6=off;` and `set $backend http://backend:8000;`, change every
`proxy_pass http://backend:8000...;` to `proxy_pass $backend;`, then run
`docker exec mcp-hub-local-edge-1 nginx -t && docker exec mcp-hub-local-edge-1 nginx -s reload`.
`infra/nginx.conf` shows the result.

### Applying a release that carries a migration

After the deployment is approved, a release whose migrations lead in a straight line from the live
schema to the release's schema is migrated by the controller itself:

1. Before anything changes: the release's migration files are read (never executed) and must form a
   forward chain from the live revision; the running backend must report the live revision; the public
   site must be healthy. A downgrade, a merge revision or an unknown revision still stops with
   `SCHEMA_CHANGE_IS_NOT_A_FORWARD_UPGRADE_NO_LIVE_CHANGES_MADE` for an operator.
2. The new images are loaded and verified, and a verified `pg_dump` is written to `shared/backups`.
3. `alembic upgrade head` runs once in a one-off container of the new backend image with the backend
   command's own secret loading (it builds `DATABASE_URL` from `/secrets/env`). PostgreSQL applies the
   whole upgrade in one transaction; a failure leaves the database and the running release unchanged
   (`MIGRATION_FAILED_NO_LIVE_CHANGES_MADE`).
4. The new containers start. If the release is unhealthy, the controller runs `alembic downgrade <previous
   revision>` with the new image, because older code refuses a newer schema, and then restores the previous
   images. If that downgrade fails it stops with `ROLLBACK_DOWNGRADE_FAILED_RESTORE_BACKUP_OPERATOR_REQUIRED`
   and the backup from step 2 is the way back.

The deployment result lists the applied revisions under `migrated`. The controller is server-owned:
copy a changed `docker_deploy.py` to `/usr/local/libexec/mcp-hub-docker-deploy/` by hand (keep a backup).

### Diagnosing a failed deployment

The controller prints flushed JSON progress events with fixed phase names such as
`image_import`, `migration_upgrade`, `activation`, `release_health`, and
`rollback_activation`. The latest event is also saved in `shared/docker-progress.json`.
These events contain no command output or application credentials.

Failed commands and Python exceptions are saved separately as private mode-`0600`
files: `shared/docker-command-error-*.json` and `shared/docker-phase-error-*.json`.
The phase error points to its command error file where available. Read these **on
the server**; raw Docker/Compose output may contain credentials, so do not paste
these files into chat, CI logs, issues, or artifacts. Writing diagnostics or losing
the SSH output connection must not prevent rollback. Retain or remove these files
under the same operator policy as the private Compose documents and backups.

Ordinary Docker inspection commands have a 30-second timeout. Image import and
application activation retain their explicit longer limits. Migrations set
`PGCONNECT_TIMEOUT=10` and session-only PostgreSQL `lock_timeout=5s` and
`statement_timeout=120s`, so waiting DDL fails rather than blocking queries indefinitely.
These settings apply only to the migration container. A CLI timeout removes that
uniquely named container before the controller checks the resulting schema.
Failure to stop it reports `MIGRATION_CLEANUP_FAILED_OPERATOR_RECOVERY_REQUIRED`;
failure to restore the previous containers reports `ROLLBACK_FAILED_OPERATOR_RECOVERY_REQUIRED`.

If a deployment fails, first inspect `docker-progress.json` and the indicated
private diagnostics locally. Check the current containers, public `/ready`, and
`/release-version.json` before taking recovery actions. A `Created` edge has not
started, so empty application logs are expected; it does not prove why Compose
failed. Avoid retrying a deployment merely because the old release is healthy again.

### Repairing a legacy document with repeated dollar escaping

A production incident left a frozen document at 100,670,011 bytes, of which
100,663,296 dollars were in the dormant `ready` service's display command.
Even `docker compose config` then timed out while the running application remained
healthy. A minimal Compose fixture parsed in 0.17 seconds. The repeating
render/escape cycle above caused this growth; increasing the command timeout does
not repair the document.

Install the corrected `docker_deploy.py` and `repair_compose.py` alongside the
existing `deploy.py` and `image_archive.py`, retaining private root ownership.
Then run as the server operator:

```sh
python3 /usr/local/libexec/mcp-hub-docker-deploy/repair_compose.py /www/wwwroot/mcp-hub-deploy
```

This takes the deployment lock, reads the private document referenced by
`shared/docker-state.json`, and validates the three known `ready` display variables
before reducing their dollar runs to one escaped pair each. Custom variables or
other oversized content require review. It writes a compact private document,
validates it, backs up the state, and only then switches the state's Compose pointer.
The original large document remains as the backup of its contents. It does not
invoke Docker or modify running containers, application secrets, database, images,
or protected server files. Repeating it reports `already_compact`.

Verify public readiness and the new document size before the next controlled
deployment. Later releases must retain stable dollar counts; the isolated smoke
test exercises two consecutive real deployments to check this before rollback.

## Verification and retention

Run `python -m unittest discover -s deploy/aapanel/tests -v` for the controller
boundary tests. POSIX-only filesystem tests run in Linux CI. The
`docker-deploy-smoke` CI job additionally builds a uniquely named disposable
stack and verifies a real release, backup, preserved database administrator
records, stable volume/container identities, and rollback after an injected
backend startup failure. It refuses execution outside GitHub CI.

Keep enough disk space for previous images and database backups.

After a release passes its health and public-version checks, the controller tidies
up once, and a failure there never fails the release. It deletes the uploaded
`incoming/<commit>.tar.gz` and `<commit>.images.tar.gz` files (rollback reuses the
loaded images and saved Compose files, not the uploads), and it untags the
`mcp-hub-ci-backend` and `mcp-hub-ci-edge` images of earlier deployments. The active
release's images and those of the release it replaced stay, and Docker refuses to
remove an image a container still uses. A release that fails keeps its uploads so
the job can be re-run. Nothing else is pruned: no volumes, no unrelated images,
containers or networks. `releases/`, `shared/backups` and the Compose files saved per
release grow with every deployment, so review their retention separately and keep a
restore-tested database backup.
