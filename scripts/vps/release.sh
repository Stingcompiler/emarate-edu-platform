#!/usr/bin/env bash
# Installs the release waiting in /tmp (ecst-backend.tgz, ecst-portal.tgz, ecst-site-src.tgz)
# and records it. Run as root on the server, by scripts/deploy-vps.sh (from a laptop) and by
# scripts/vps/autodeploy.sh (on the server, after CI passes on main):
#
#   release.sh all|backend|portal|site <commit>
#
# The previous release is kept beside the live one (/opt/ecst/previous) so a failed backend
# step puts it back, and `deploy-vps.sh rollback` can bring it back later. One release at a
# time: a manual deploy and the auto-deploy wait for each other.
exec 8>/run/ecst-release.lock
flock 8
set -euo pipefail
action="$1"; sha="$2"
mkdir -p /opt/ecst/previous/deployed /opt/ecst/deployed
keep() { [ ! -d "/opt/ecst/$1" ] || rsync -a --delete --exclude media --exclude staticfiles \
           "/opt/ecst/$1/" "/opt/ecst/previous/$1/"
         [ ! -f "/opt/ecst/deployed/$2" ] || cp "/opt/ecst/deployed/$2" "/opt/ecst/previous/deployed/$2"; }
mark() { echo "$sha $(date -Is)" > "/opt/ecst/deployed/$1"; }
unpack() { rm -rf "/tmp/ecst-$1" && mkdir "/tmp/ecst-$1" && tar -xzf "/tmp/ecst-$1.tgz" -C "/tmp/ecst-$1" 2>/dev/null && rm -f "/tmp/ecst-$1.tgz"; }
# The workers: the long-jobs one too once it is installed (review 2026-12-16, L2-003).
workers() { echo ecst-worker; systemctl cat ecst-worker-heavy.service >/dev/null 2>&1 && echo ecst-worker-heavy || true; }
run() { sudo -u ecst bash -c 'set -a; . /opt/ecst/env; set +a; cd /opt/ecst/app/backend; exec /opt/ecst/venv/bin/python manage.py "$@"' _ "$@"; }
# The install keeps its own uv and Python under /opt/ecst (never another project's copy).
UV=$(ls /opt/ecst/tools/bin/uv 2>/dev/null || command -v uv || true)
sync_libraries() {
  [ -n "$UV" ] || { echo "uv not found on the server"; return 1; }
  sudo -u ecst env UV_PROJECT_ENVIRONMENT=/opt/ecst/venv UV_CACHE_DIR=/var/tmp/ecst-uv-cache \
    UV_PYTHON_INSTALL_DIR=/opt/ecst/.uv-python UV_PYTHON_DOWNLOADS=never \
    "$UV" sync --frozen --no-dev --extra prod --project /opt/ecst/app/backend -q
}
healthy() {
  # The API answers only to its own host names (DJANGO_ALLOWED_HOSTS).
  local host
  host=$(grep '^DJANGO_ALLOWED_HOSTS=' /opt/ecst/env | cut -d= -f2- | tr -d '"' | cut -d, -f1)
  for _ in $(seq 1 20); do
    # As Caddy sends it (HTTPS), or Django answers 301 and a redirect is not "healthy".
    [ "$(curl -s -o /dev/null -w '%{http_code}' -m 5 -H "Host: $host" \
      -H 'X-Forwarded-Proto: https' http://127.0.0.1:8100/api/public/health)" = 200 ] && return 0
    sleep 2
  done
  return 1
}
restore_backend() {
  echo "BACKEND DEPLOY FAILED ($1): putting the previous release back" >&2
  rsync -a --delete --exclude media --exclude staticfiles /opt/ecst/previous/app/ /opt/ecst/app/
  ln -sfn /opt/ecst/media /opt/ecst/app/backend/media && chown -R ecst:ecst /opt/ecst/app
  sync_libraries || true
  systemctl restart ecst-api $(workers)
  healthy && echo "previous release is serving again" >&2 || echo "PREVIOUS RELEASE ALSO UNHEALTHY" >&2
  exit 1
}

if [ "$action" = all ] || [ "$action" = backend ]; then
  # A backup being made or restored by the worker would be cut short by the restart below
  # (review 2026-11-15, R119): wait for it — two hours at most, then deploy anyway.
  run maintenance --wait-idle 7200 2>/dev/null || echo "a backup or restore is still running (or the installed release predates the check); deploying anyway" >&2
  keep app backend; unpack backend
  rsync -a --delete --exclude media --exclude staticfiles --exclude __pycache__ /tmp/ecst-backend/ /opt/ecst/app/
  rm -rf /tmp/ecst-backend
  ln -sfn /opt/ecst/media /opt/ecst/app/backend/media && chown -R ecst:ecst /opt/ecst/app
  sync_libraries || restore_backend "uv sync"
  # A migration that goes wrong is undone only from a backup: with migrations waiting, take one
  # first, or do not migrate at all (review 2026-12-16, L2-005).
  if ! run migrate --check >/dev/null 2>&1; then
    echo "migrations waiting: backing up the database first"
    run backup_database --wait 3600 | tail -1 || restore_backend "backup before migrate"
  fi
  run migrate --noinput | tail -1 || restore_backend "migrate"
  run collectstatic --noinput | tail -1 || restore_backend "collectstatic"
  # The new code imports and its URLs load before the API is pointed at it.
  run check | tail -1 || restore_backend "check"
  # The API reloads its workers one by one (gunicorn HUP): requests in flight finish and nobody
  # sees a 502, an exam's autosave included (review 2026-12-16, L2-013). Before the unit has an
  # ExecReload (scripts/deploy-vps.sh install), a restart as before.
  systemctl reload ecst-api 2>/dev/null || systemctl restart ecst-api
  systemctl restart $(workers)
  sleep 5 # the new workers take over before the health check
  healthy || restore_backend "health check"
  echo "services: $(systemctl is-active ecst-api $(workers) | tr '\n' ' ')"
  mark backend
fi
if [ "$action" = all ] || [ "$action" = portal ]; then
  keep portal portal; unpack portal
  rsync -a --delete-after /tmp/ecst-portal/ /opt/ecst/portal/ && rm -rf /tmp/ecst-portal
  chown -R ecst:ecst /opt/ecst/portal && echo "portal deployed"
  mark portal
fi
if [ "$action" = all ] || [ "$action" = site ]; then
  keep src site; unpack site-src
  rsync -a --delete --exclude node_modules --exclude dist /tmp/ecst-site-src/ /opt/ecst/src/
  rm -rf /tmp/ecst-site-src && chown -R ecst:ecst /opt/ecst/src
  # The build service publishes only a successful build; record the site only then.
  if systemctl start ecst-site-build.service; then
    journalctl -u ecst-site-build --since -3min --no-pager -o cat | grep -E "site published" | tail -1
    mark site
  else
    echo "SITE BUILD FAILED: the published site is unchanged" >&2; exit 1
  fi
fi
for part in backend portal site; do
  printf '%-8s %s\n' "$part" "$(cat /opt/ecst/deployed/$part 2>/dev/null || echo 'not recorded')"
done
