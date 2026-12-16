#!/usr/bin/env bash
# Deploys main on the server once CI has passed on it (docs/runbook.md §3, "Auto-deploy").
# Run as root by ecst-autodeploy.timer every two minutes; nothing happens while the deployed
# commit is main's. The server only reads the public repository: no key or secret on GitHub
# can reach this machine.
#
#   1. fetch main into /opt/ecst/repo (shallow, as the ecst user);
#   2. ask GitHub for the commit's check runs: wait while any runs, skip the commit if any
#      failed (the next merge brings a new one);
#   3. build everything first, in a throwaway folder: the backend and site archives, and the
#      portal with a throwaway Python environment of that commit (for the API schema);
#   4. only then release, with the INSTALLED release step (/opt/ecst/bin/release: migrations,
#      health check, the previous release put back if the backend fails).
#
# Root never runs a script from the commit it deploys (review 2026-12-16, L2-006): a merge
# changes the application, not what runs as root. release.sh, this script and the systemd
# units are installed on purpose with `scripts/deploy-vps.sh install`; when the deployed
# commit's copies differ from the installed ones, the log says so.
#
# Each commit is tried once: /opt/ecst/deployed/autodeploy records "<commit> <result> <time>".
# A failed build or release exits non-zero, so ecst-alert@ mails the operators; deploy that
# commit by hand (scripts/deploy-vps.sh) or merge a fix. Settings: /opt/ecst/autodeploy.env
# (VITE_SITE_URL, GITHUB_TOKEN for the private repository, optional GITHUB_REPO); never in the
# repository. git reads the same token from the ecst user's credential store.
#
# Check that a branch builds on the server without releasing or recording anything:
#   sudo AUTODEPLOY_DRY_RUN=1 AUTODEPLOY_REF=<branch> /opt/ecst/bin/autodeploy
# Build and release main again (CI must have passed on it), e.g. after the domain changed:
#   sudo AUTODEPLOY_FORCE=1 /opt/ecst/bin/autodeploy
set -euo pipefail
exec 9>/run/ecst-autodeploy.lock
flock -n 9 || exit 0 # a run is still going

# shellcheck source=/dev/null
. /opt/ecst/autodeploy.env
: "${VITE_SITE_URL:?Set VITE_SITE_URL in /opt/ecst/autodeploy.env}"
GITHUB_REPO="${GITHUB_REPO:-Stingcompiler/emarate-edu-platform}"
REPO=/opt/ecst/repo
STATE=/opt/ecst/deployed/autodeploy
DRY_RUN="${AUTODEPLOY_DRY_RUN:-}"
REF="${AUTODEPLOY_REF:-main}"
[ "$REF" = main ] || [ -n "$DRY_RUN" ] || { echo "Only main is deployed; use AUTODEPLOY_DRY_RUN=1" >&2; exit 2; }
# The CI jobs that must pass (.github/workflows/ci.yml); keep in step with their names.
REQUIRED='["Backend (sqlite)", "Backend (postgres)", "Frontend (typecheck, build, API client)", "End-to-end (Playwright)"]'

as_ecst() {
  sudo -u ecst env HOME=/opt/ecst COREPACK_HOME=/opt/ecst/.corepack \
    PATH="${work:-/nonexistent}/bin:/opt/ecst/node/bin:/opt/ecst/tools/bin:/usr/bin:/bin" \
    UV_CACHE_DIR=/var/tmp/ecst-uv-cache UV_PYTHON_INSTALL_DIR=/opt/ecst/.uv-python \
    UV_PYTHON_DOWNLOADS=never COREPACK_ENABLE_DOWNLOAD_PROMPT=0 "$@"
}

if [ ! -d "$REPO/.git" ]; then
  install -d -o ecst -g ecst "$REPO"
  as_ecst git clone -q --depth 1 --branch main "https://github.com/$GITHUB_REPO.git" "$REPO"
fi
as_ecst git -C "$REPO" fetch -q --depth 1 origin "$REF"
sha=$(as_ecst git -C "$REPO" rev-parse FETCH_HEAD)

# success | failure | pending: the required CI jobs on that commit, from GitHub Actions. The
# repository is private (owner, 2026-12-01): GITHUB_TOKEN (autodeploy.env, a read-only token for
# this repository: Contents and Actions; scripts/vps/set-github-access.sh) goes in a header from
# Python's environment — never on a command line, where sudo's log or ps would show it.
ci_state() {
  GITHUB_TOKEN="${GITHUB_TOKEN:-}" python3 - "$GITHUB_REPO" "$1" "$REQUIRED" <<'PY'
import json, os, sys, urllib.request

repo, sha, required = sys.argv[1], sys.argv[2], set(json.loads(sys.argv[3]))


def get(path):
    request = urllib.request.Request(
        "https://api.github.com" + path,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "ecst-autodeploy"},
    )
    if os.environ.get("GITHUB_TOKEN"):
        request.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


try:
    jobs = {}
    for run in get(f"/repos/{repo}/actions/runs?head_sha={sha}&per_page=20")["workflow_runs"]:
        for job in get(f"/repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]:
            jobs.setdefault(job["name"], job)  # the newest run's first
except Exception:
    print("pending")  # GitHub unreachable: next time
    sys.exit()
if not required <= jobs.keys() or any(jobs[n]["status"] != "completed" for n in required):
    print("pending")
elif all(jobs[n]["conclusion"] == "success" for n in required):
    print("success")
else:
    print("failure")
PY
}

if [ -n "$DRY_RUN" ]; then
  echo "Dry run: building ${sha:0:7} ($REF); nothing is released or recorded"
else
  deployed=$(cut -d' ' -f1 /opt/ecst/deployed/backend 2>/dev/null || true)
  # AUTODEPLOY_FORCE=1 builds and releases main again though it runs already: after a setting
  # the builds read changed (scripts/vps/set-domain.sh — the portal's VITE_SITE_URL).
  if [ -z "${AUTODEPLOY_FORCE:-}" ]; then
    [ -n "$deployed" ] && [[ "$sha" == "$deployed"* ]] && exit 0 # main is what runs
    grep -q "^$sha " "$STATE" 2>/dev/null && exit 0                # tried already
  fi
  case "$(ci_state "$sha")" in
    success) ;;
    failure)
      echo "$sha ci-failed $(date -Is)" >"$STATE"
      echo "CI failed on main ${sha:0:7}: not deployed"
      exit 0
      ;;
    *) exit 0 ;; # still running (or GitHub unreachable): next time
  esac
fi

# Not while a student is writing an exam (review 2026-12-16, L2-013): the migrations and the
# workers' restart wait for the last attempt (the exam's own minute task submits it at its
# deadline). Said once per commit; AUTODEPLOY_FORCE=1 goes ahead anyway. Running code that
# does not know the check yet (exit 2) does not hold the deploy. Checked before the build, so an
# exam that starts during the build (a few minutes) still sees the reload (no 502 since L2-013).
if [ -z "$DRY_RUN" ] && [ -z "${AUTODEPLOY_FORCE:-}" ]; then
  writing=0
  sudo -u ecst bash -c 'set -a; . /opt/ecst/env; set +a; cd /opt/ecst/app/backend
    exec /opt/ecst/venv/bin/python manage.py maintenance --exams-running' >/dev/null 2>&1 || writing=$?
  if [ "$writing" = 3 ]; then
    [ "$(cat /run/ecst-autodeploy.waiting 2>/dev/null)" = "$sha" ] ||
      echo "main ${sha:0:7} waits: a student is writing an exam"
    echo "$sha" >/run/ecst-autodeploy.waiting
    exit 0
  fi
  rm -f /run/ecst-autodeploy.waiting
fi

[ -n "$DRY_RUN" ] || {
  echo "Auto-deploying main ${sha:0:7} (CI passed)"
  echo "$sha started $(date -Is)" >"$STATE"
}
work=$(mktemp -d /var/tmp/ecst-autodeploy.XXXXXX)
chown ecst:ecst "$work"
trap 'rm -rf "$work"' EXIT
# pnpm comes through corepack here; the build scripts call `pnpm` by name.
install -d -o ecst -g ecst "$work/bin"
printf '#!/bin/sh\nexec corepack pnpm "$@"\n' >"$work/bin/pnpm"
chmod 755 "$work/bin/pnpm"
fail() {
  [ -n "$DRY_RUN" ] || echo "$sha failed $(date -Is) $1" >"$STATE"
  echo "AUTO-DEPLOY FAILED (${sha:0:7}, $1): the running release is unchanged unless said above" >&2
  exit 1
}

# 3. Build everything before touching the live release.
as_ecst git -C "$REPO" archive --format=tar.gz -o "$work/backend.tgz" "$sha" backend scripts ||
  fail "backend archive"
as_ecst git -C "$REPO" archive --format=tar.gz -o "$work/site.tgz" "$sha" \
  apps/landing packages package.json pnpm-lock.yaml pnpm-workspace.yaml || fail "site archive"
as_ecst mkdir "$work/tree"
as_ecst bash -c "git -C '$REPO' archive '$sha' | tar -x -C '$work/tree'" || fail "source tree"
as_ecst uv sync -q --frozen --no-dev --project "$work/tree/backend" ||
  fail "python environment for the API schema"
(
  cd "$work/tree"
  as_ecst pnpm install --frozen-lockfile --silent &&
    as_ecst env API_SCHEMA_PYTHON="$work/tree/backend/.venv/bin/python" \
      DJANGO_SETTINGS_MODULE=config.settings.dev pnpm api:generate >/dev/null &&
    as_ecst env VITE_SITE_URL="$VITE_SITE_URL" pnpm --filter @ecst/portal build >/dev/null
) || fail "portal build"
as_ecst tar -czf "$work/portal.tgz" -C "$work/tree/apps/portal/dist" . || fail "portal archive"

if [ -n "$DRY_RUN" ]; then
  echo "Dry run: ${sha:0:7} builds (backend $(du -h "$work/backend.tgz" | cut -f1), portal $(du -h "$work/portal.tgz" | cut -f1), site $(du -h "$work/site.tgz" | cut -f1))"
  exit 0
fi

# 4. Release with the installed release step (as the manual deploy does).
install -m 600 "$work/backend.tgz" /tmp/ecst-backend.tgz
install -m 600 "$work/portal.tgz" /tmp/ecst-portal.tgz
install -m 600 "$work/site.tgz" /tmp/ecst-site-src.tgz
[ -x /opt/ecst/bin/release ] || fail "release step not installed (scripts/deploy-vps.sh install)"
/opt/ecst/bin/release all "${sha:0:7}" || fail "release"
for f in release autodeploy; do
  cmp -s "$work/tree/scripts/vps/$f.sh" "/opt/ecst/bin/$f" ||
    echo "note: scripts/vps/$f.sh of ${sha:0:7} differs from the installed one (scripts/deploy-vps.sh install)"
done
echo "$sha deployed $(date -Is)" >"$STATE"
echo "Auto-deployed main ${sha:0:7}"
