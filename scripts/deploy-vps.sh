#!/usr/bin/env bash
# Deploys origin/main to a single-server install (docs/runbook.md §3, "VPS") and keeps the
# previous release beside it, so `rollback` brings it back in one step.
#
#   ECST_SSH=user@host scripts/deploy-vps.sh [all|backend|portal|site]
#   ECST_SSH=user@host scripts/deploy-vps.sh rollback [backend|portal|site|all]
#   ECST_SSH=user@host scripts/deploy-vps.sh status
#   ECST_SSH=user@host scripts/deploy-vps.sh install-check   what `install` would change
#   ECST_SSH=user@host scripts/deploy-vps.sh install         install origin/main's release step,
#       auto-deploy and systemd units (scripts/vps/install-server-files.sh). Root runs only these
#       installed copies, never the ones in a commit being deployed (review 2026-12-16, L2-006).
#
# ECST_SSH_KEY picks the key (default: the agent's). VITE_SITE_URL (the public site's address,
# for the portal's links) is required when the portal is deployed. The server address never
# goes in this public repository.
# Layout on the server: /opt/ecst/{app,portal,src} live, /opt/ecst/previous/* the last
# release, /opt/ecst/deployed/<part> the commit each part runs. The backend step
# (scripts/vps/release.sh) syncs the Python libraries from uv.lock (with the `prod` extra:
# gunicorn, psycopg, redis, …), restarts, and checks /api/public/health for a 200; if any of
# that fails it puts the previous release back and records nothing (review 2026-10-04, A12/A13).
# Normally main deploys itself once CI passes (scripts/vps/autodeploy.sh, runbook §3); this
# script is the manual way, and the only way to roll back.
# Database migrations are not undone by a rollback; a migration that removes data needs a
# restore (runbook §5).
set -euo pipefail

: "${ECST_SSH:?Set ECST_SSH=user@host}"
ACTION="${1:-all}"
PART="${2:-all}"
SSH=(ssh -o BatchMode=yes ${ECST_SSH_KEY:+-i "$ECST_SSH_KEY"} "$ECST_SSH")
SCP=(scp -q -o BatchMode=yes ${ECST_SSH_KEY:+-i "$ECST_SSH_KEY"})
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cd "$ROOT"

# Runs the script on stdin as root on the server; arguments are plain words (no spaces).
remote() { "${SSH[@]}" "sudo -n bash -s -- $*"; }

if [ "$ACTION" = "status" ]; then
  remote <<'R'
for part in backend portal site; do
  printf '%-8s %s\n' "$part" "$(cat /opt/ecst/deployed/$part 2>/dev/null || echo 'not recorded')"
done
systemctl is-active ecst-api ecst-worker | tr '\n' ' '; echo
systemctl list-timers --no-pager ecst-backup.timer ecst-site-build.timer | sed -n '2,3p'
R
  exit 0
fi

if [ "$ACTION" = "rollback" ]; then
  remote "$PART" <<'R'
set -euo pipefail
part="$1"
back() { [ -d "/opt/ecst/previous/$1" ] || { echo "no previous $1"; return 0; }
         rsync -a --delete --exclude media --exclude staticfiles "/opt/ecst/previous/$1/" "/opt/ecst/$1/"
         [ ! -f "/opt/ecst/previous/deployed/$2" ] || cp "/opt/ecst/previous/deployed/$2" "/opt/ecst/deployed/$2"
         echo "$2 rolled back to $(cat /opt/ecst/deployed/$2 2>/dev/null || echo '?')"; }
case "$part" in backend|all)
  back app backend; ln -sfn /opt/ecst/media /opt/ecst/app/backend/media
  UV=$(ls /opt/ecst/tools/bin/uv 2>/dev/null || command -v uv)
  sudo -u ecst env UV_PROJECT_ENVIRONMENT=/opt/ecst/venv UV_CACHE_DIR=/var/tmp/ecst-uv-cache \
    UV_PYTHON_INSTALL_DIR=/opt/ecst/.uv-python UV_PYTHON_DOWNLOADS=never \
    "$UV" sync --frozen --no-dev --extra prod --project /opt/ecst/app/backend -q
  systemctl restart ecst-api ecst-worker $(systemctl cat ecst-worker-heavy.service >/dev/null 2>&1 && echo ecst-worker-heavy);; esac
case "$part" in portal|all) back portal portal;; esac
case "$part" in site|all) back src site; systemctl start ecst-site-build.service;; esac
R
  exit 0
fi

if [ "$ACTION" = install ] || [ "$ACTION" = install-check ]; then
  git fetch -q origin
  echo "Server files of origin/main ($(git rev-parse --short origin/main)): $ACTION"
  git archive --format=tar.gz -o "$TMP/vps.tgz" origin/main scripts/vps
  "${SCP[@]}" "$TMP/vps.tgz" "$ECST_SSH:/tmp/ecst-vps.tgz"
  remote "$ACTION" <<'R'
set -euo pipefail
dir=$(mktemp -d); trap 'rm -rf "$dir" /tmp/ecst-vps.tgz' EXIT
tar -xzf /tmp/ecst-vps.tgz -C "$dir"
flag=""; [ "$1" = install-check ] && flag=--check
exec 8>/run/ecst-release.lock; flock 8 # not while a release runs
bash "$dir/scripts/vps/install-server-files.sh" "$dir/scripts/vps" $flag
R
  exit 0
fi

case "$ACTION" in all|backend|portal|site) ;; *) echo "unknown action: $ACTION" >&2; exit 2;; esac

git fetch -q origin
SHA="$(git rev-parse --short origin/main)"
echo "Deploying origin/main ($SHA): $ACTION"

if [ "$ACTION" = all ] || [ "$ACTION" = backend ]; then
  git archive --format=tar.gz -o "$TMP/backend.tgz" origin/main backend scripts
  "${SCP[@]}" "$TMP/backend.tgz" "$ECST_SSH:/tmp/ecst-backend.tgz"
fi
if [ "$ACTION" = all ] || [ "$ACTION" = site ]; then
  git archive --format=tar.gz -o "$TMP/site.tgz" origin/main \
    apps/landing packages package.json pnpm-lock.yaml pnpm-workspace.yaml
  "${SCP[@]}" "$TMP/site.tgz" "$ECST_SSH:/tmp/ecst-site-src.tgz"
fi
if [ "$ACTION" = all ] || [ "$ACTION" = portal ]; then
  : "${VITE_SITE_URL:?Set VITE_SITE_URL (the public site, e.g. https://example.org/ar/) for the portal build}"
  # Build exactly origin/main, not the working tree.
  git worktree add -q --detach "$TMP/tree" origin/main
  (cd "$TMP/tree" && pnpm install --frozen-lockfile --silent && pnpm api:generate >/dev/null \
    && VITE_SITE_URL="$VITE_SITE_URL" pnpm --filter @ecst/portal build >/dev/null)
  COPYFILE_DISABLE=1 tar -czf "$TMP/portal.tgz" -C "$TMP/tree/apps/portal/dist" .
  git worktree remove --force "$TMP/tree"
  "${SCP[@]}" "$TMP/portal.tgz" "$ECST_SSH:/tmp/ecst-portal.tgz"
fi

# The installed release step (`install` above), never the copy in the commit.
remote "$ACTION" "$SHA" <<'R'
[ -x /opt/ecst/bin/release ] || { echo "release step not installed: run scripts/deploy-vps.sh install" >&2; exit 1; }
exec /opt/ecst/bin/release "$@"
R
