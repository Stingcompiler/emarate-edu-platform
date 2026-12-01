#!/usr/bin/env bash
# Lets the server read the private repository (owner, 2026-12-01: the repository is private): a
# fine-grained GitHub token that can only read this one repository — «Contents: Read-only» and
# «Actions: Read-only». Auto-deploy fetches the code with it and reads the CI results with it.
#
# The token is typed here (hidden), stored on the server only — /opt/ecst/autodeploy.env
# (GITHUB_TOKEN) and the ecst user's git credential store (/opt/ecst/.git-credentials, 600) —
# never in the repository, a command line or a log. Run as root with a terminal, with the
# repository's autodeploy.sh beside it (auto-deploy cannot fetch its own new version while the
# server cannot read the repository):
#
#   scp scripts/vps/set-github-access.sh scripts/vps/autodeploy.sh <server>:/tmp/
#   ssh -t <server> 'sudo bash /tmp/set-github-access.sh'
#
# Run it again with a new token when the old one expires.
set -euo pipefail
DEPLOY_ENV=/opt/ecst/autodeploy.env
CREDENTIALS=/opt/ecst/.git-credentials
REPO=/opt/ecst/repo
here=$(cd "$(dirname "$0")" && pwd)

[ -t 0 ] || { echo "run it with a terminal (ssh -t); nothing was changed" >&2; exit 1; }
[ -f "$here/autodeploy.sh" ] || { echo "autodeploy.sh is not beside this script (copy both); nothing was changed" >&2; exit 1; }
# shellcheck source=/dev/null
GITHUB_REPO=$(. "$DEPLOY_ENV"; echo "${GITHUB_REPO:-Stingcompiler/emarate-edu-platform}")

echo "GitHub → Settings → Developer settings → Fine-grained tokens → Generate new token:"
echo "  repository access: only $GITHUB_REPO; permissions: Contents and Actions, Read-only."
while true; do
  read -r -s -p "The token (github_pat_…): " token
  echo
  token="${token//[[:space:]]/}"
  # Checked before anything is saved: it must read the repository and its CI runs.
  if GITHUB_TOKEN="$token" python3 - "$GITHUB_REPO" <<'PY'
import json, os, sys, urllib.request

repo = sys.argv[1]
for path in (f"/repos/{repo}", f"/repos/{repo}/actions/runs?per_page=1"):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "ecst-autodeploy",
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        },
    )
    try:
        urllib.request.urlopen(request, timeout=20).read()
    except Exception as error:
        print(f"   the token cannot read {path.split('?')[0]} ({getattr(error, 'code', error)})")
        sys.exit(1)
PY
  then
    break
  fi
  echo "   check the repository and the two permissions, then paste it again" >&2
done

# 1. autodeploy.env (kept with its owner and mode; a copy first).
cp -p "$DEPLOY_ENV" "$DEPLOY_ENV.bak-$(date +%Y%m%d%H%M%S)"
tmp=$(mktemp "$DEPLOY_ENV.XXXXXX")
chmod --reference="$DEPLOY_ENV" "$tmp"
chown --reference="$DEPLOY_ENV" "$tmp"
grep -v '^GITHUB_TOKEN=' "$DEPLOY_ENV" >"$tmp" || true
printf 'GITHUB_TOKEN=%s\n' "$token" >>"$tmp"
mv "$tmp" "$DEPLOY_ENV"

# 2. git, for the ecst user (the auto-deploy fetches as ecst).
umask 077
printf 'https://x-access-token:%s@github.com\n' "$token" >"$CREDENTIALS"
chown ecst:ecst "$CREDENTIALS"
chmod 600 "$CREDENTIALS"
sudo -u ecst env HOME=/opt/ecst git config --global credential.helper store
unset token
echo "1/3 the token is saved on the server"

# 3. The new auto-deploy (it reads CI from GitHub Actions with the token), then a fetch.
install -m 755 "$here/autodeploy.sh" /opt/ecst/bin/autodeploy
echo "2/3 auto-deploy updated"
if sudo -u ecst env HOME=/opt/ecst git -C "$REPO" fetch -q --depth 1 origin main; then
  echo "3/3 the server reads the repository again: auto-deploy is back"
  systemctl reset-failed ecst-autodeploy.service 2>/dev/null || true
else
  echo "3/3 the fetch still fails — check the token's repository" >&2
  exit 1
fi
