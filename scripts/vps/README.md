# The server (VPS) setup

Production runs on one shared VPS under `/opt/ecst` (docs/runbook.md §3). Everything that runs
there as root or as a service is kept here, so the server can be read, reviewed and rebuilt from
the repository (review 2026-12-16, L2-012). No secret is in any of these files: settings come from
`/opt/ecst/env` and `/opt/ecst/autodeploy.env` on the server.

| Here | On the server | Installed by |
|---|---|---|
| `release.sh` | `/opt/ecst/bin/release` | `install-server-files.sh` |
| `autodeploy.sh` | `/opt/ecst/bin/autodeploy` | `install-server-files.sh` |
| `systemd/*` | `/etc/systemd/system/` | `install-server-files.sh` |
| `bin/build-site`, `bin/build-site-coalesce`, `bin/rebuild-hook` | `/opt/ecst/bin/` | `set-domain.sh`, `install-site-build-coalesce.sh` (copies kept here for reference) |
| `caddy/ecst.caddy` | `/etc/caddy/ecst.caddy` | by hand (the Caddyfile is shared with other sites) |
| `../ops/healthcheck.sh` | runs from `/opt/ecst/app/scripts/ops/` | every deploy (it ships with the backend) |

Root runs only what was installed on purpose: the auto-deploy releases with the installed
`/opt/ecst/bin/release`, never with the copy in the commit it deploys (L2-006). After a change to
any file in the table marked `install-server-files.sh`, install it from a laptop:

    scripts/deploy-vps.sh install
