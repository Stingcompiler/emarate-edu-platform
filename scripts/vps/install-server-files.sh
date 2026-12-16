#!/usr/bin/env bash
# Installs the server's own files from a copy of scripts/vps (review 2026-12-16, L2-006, L2-012):
# the release step (/opt/ecst/bin/release), the auto-deploy (/opt/ecst/bin/autodeploy) and the
# systemd units with their drop-ins (/etc/systemd/system). Run as root on the server, by
#
#   scripts/deploy-vps.sh install         (from a laptop: shows what changes, then installs)
#   scripts/deploy-vps.sh install-check   (shows only)
#
# The auto-deploy no longer runs these from the commit it deploys: root runs only what someone
# installed on purpose. Units are reloaded (daemon-reload) but no running service is restarted,
# except that the long-jobs worker is enabled and started; an ExecStart change takes effect at
# the service's next restart (the next deploy). Caddy and the site-build scripts are not
# installed here (scripts/vps/README.md).
set -euo pipefail
src="${1:?usage: install-server-files.sh <scripts/vps folder> [--check]}"
check="${2:-}"
cd "$src"

# What would change: each file against the installed one.
pairs() {
  echo "release.sh /opt/ecst/bin/release"
  echo "autodeploy.sh /opt/ecst/bin/autodeploy"
  (cd systemd && find . -type f \( -name '*.service' -o -name '*.timer' -o -name '*.socket' \
    -o -name '*.path' -o -name '*.slice' -o -name '*.conf' \) | sed 's|^\./||' | sort) |
    while read -r f; do echo "systemd/$f /etc/systemd/system/$f"; done
}
changed=0
while read -r from to; do
  if [ ! -f "$to" ]; then
    echo "new      $to"; changed=1
  elif ! cmp -s "$from" "$to"; then
    echo "changed  $to"; diff -u "$to" "$from" | sed 's/^/         /' || true; changed=1
  fi
done < <(pairs)
[ "$changed" = 1 ] || { echo "The server's files are up to date."; exit 0; }
[ "$check" != --check ] || exit 0

while read -r from to; do
  mode=644; case "$to" in /opt/ecst/bin/*) mode=755;; esac
  install -D -o root -g root -m "$mode" "$from" "$to"
done < <(pairs)
systemctl daemon-reload
systemctl enable --now ecst-worker-heavy.service
echo "installed; services: $(systemctl is-active ecst-api ecst-worker ecst-worker-heavy ecst-beat | tr '\n' ' ')"
