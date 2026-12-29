#!/usr/bin/env bash
# Moves the platform to its own domain (owner, 2026-12-01: «eust.edu.sd يصبح هو الأساسي»): the
# site on <new>, www.<new> sent to it, the portal on portal.<new>; the old addresses (<old>,
# portal.<old>) answer with a permanent redirect to the same page on the new ones, so no link
# breaks. The new domain is the official one: search engines may index it (no more noindex).
#
# From the repository on the owner's Mac (run it once to see the plan, then with --apply):
#
#   ssh -i ~/.ssh/ovh_vps_ed25519 ubuntu@<server> 'sudo bash -s -- --old=<now> --new=<next>' < scripts/vps/set-domain.sh
#   ssh -i ~/.ssh/ovh_vps_ed25519 ubuntu@<server> 'sudo bash -s -- --old=<now> --new=<next> --apply' < scripts/vps/set-domain.sh
#
# Before: the domain's A records (@, www, portal) point at this server, and no AAAA does.
# In order, stopping at the first failure (each file is copied first; Caddy is put back if its
# new configuration does not load):
#   1. /opt/ecst/env: the old site and portal addresses become the new ones; the API's allowed
#      hosts, CSRF origins and site origins keep the old ones too (harmless, and nothing fails
#      in the minute the switch takes). The sender address (DEFAULT_FROM_EMAIL) is left as it is:
#      sending from the new domain needs its own DNS records first (later);
#   2. /opt/ecst/autodeploy.env (VITE_SITE_URL) and the site build (/opt/ecst/bin/build-site:
#      SITE_URL and the other addresses; SITE_NOINDEX removed);
#   3. Caddy: the same sites under the new names, plus the redirects; checked, then reloaded;
#      certificates for the new names are fetched by Caddy itself;
#   4. the API and the worker restart; the site is rebuilt; the portal is built and released
#      again with the new address (AUTODEPLOY_FORCE=1);
#   5. checks that the new addresses answer and the old ones redirect.
# Prints which settings changed, never their values (the env file holds secrets).
set -euo pipefail
# The move to eust.edu.sd is done, and the address before it is gone (owner, 2026-12-29): a next
# move names both, --old=<the address now> --new=<the next one>.
NEW=
OLD=
APPLY=
for arg in "$@"; do
  case "$arg" in
    --apply) APPLY=1 ;;
    --new=*) NEW="${arg#--new=}" ;;
    --old=*) OLD="${arg#--old=}" ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done
[ -n "$OLD" ] && [ -n "$NEW" ] || { echo "say both: --old=<address now> --new=<next address>" >&2; exit 2; }
ENV=/opt/ecst/env
DEPLOY_ENV=/opt/ecst/autodeploy.env
BUILD=/opt/ecst/bin/build-site
CADDY=/etc/caddy/ecst.caddy
stamp=$(date +%Y%m%d%H%M%S)
say() { printf '%s\n' "$*"; }
oldre=${OLD//./\\.}

# ─── What is there, and what would change ────────────────────────────────────────────────
for f in "$ENV" "$DEPLOY_ENV" "$BUILD" "$CADDY"; do
  [ -f "$f" ] || { say "missing: $f — nothing was changed"; exit 1; }
done
ip=$(curl -4 -s -m 10 https://api.ipify.org || true)
for host in "$NEW" "www.$NEW" "portal.$NEW"; do
  a=$(getent ahostsv4 "$host" | awk 'NR==1 {print $1}')
  six=$(dig +short AAAA "$host" 2>/dev/null | grep -v '\.$' || true)
  if [ -z "$a" ] || { [ -n "$ip" ] && [ "$a" != "$ip" ]; }; then
    say "DNS: $host points at '${a:-nothing}', not this server (${ip:-?}) — fix it first"; exit 1
  fi
  [ -z "$six" ] || { say "DNS: $host has an AAAA record ($six) — delete it first"; exit 1; }
done
say "DNS: $NEW, www.$NEW and portal.$NEW point at this server, IPv4 only"

say "settings that name $OLD:"
grep -E "^[A-Z_]+=.*$oldre" "$ENV" | cut -d= -f1 | grep -v '^DEFAULT_FROM_EMAIL$' | sed 's/^/  env: /' || true
grep -E "^[A-Z_]+=.*$oldre" "$DEPLOY_ENV" | cut -d= -f1 | sed 's/^/  autodeploy: /' || true
grep -noE "[A-Z_]+=[^ ]*($oldre)|SITE_NOINDEX=" "$BUILD" | sed 's/=.*//; s/^/  build-site line /' || true
say "  Caddy: $(grep -c "$oldre" "$CADDY") line(s)"
grep -q '^DEFAULT_FROM_EMAIL=.*'"$oldre" "$ENV" && say "  (the sender address keeps $OLD: email on the new domain comes later)"
links=$(sudo -u postgres psql -d ecst -At -c "
  select (select count(*) from content_page where blocks::text like '%$OLD%')
       + (select count(*) from content_menuitem where url like '%$OLD%')
       + (select count(*) from content_sitesettings where licence_url like '%$OLD%' or social::text like '%$OLD%')
       + (select count(*) from content_news where body like '%$OLD%')
       + (select count(*) from content_announcement where body like '%$OLD%');" 2>/dev/null || echo "?")
say "  site content (pages, menus, news, announcements, settings) linking to $OLD: $links"
say "  (such links keep working through the redirect; edit them in the control panel when convenient)"

if [ -z "$APPLY" ]; then
  say ""
  say "Nothing was changed. Run it again with --apply to move to $NEW."
  exit 0
fi

# ─── Caddy first: the new configuration is checked before any setting changes ───────────
for f in "$ENV" "$DEPLOY_ENV" "$BUILD" "$CADDY"; do cp -p "$f" "$f.before-$NEW-$stamp"; done
say "copies kept: *.before-$NEW-$stamp"
sed -i "s/$oldre/$NEW/g" "$CADDY"
{
  echo ""
  echo "# The old addresses and www lead to the same page on $NEW (scripts/vps/set-domain.sh)."
  grep -q "www\.$NEW" "$CADDY" || printf 'www.%s {\n\tredir https://%s{uri} permanent\n}\n' "$NEW" "$NEW"
  printf '%s {\n\tredir https://%s{uri} permanent\n}\n' "$OLD" "$NEW"
  printf 'portal.%s {\n\tredir https://portal.%s{uri} permanent\n}\n' "$OLD" "$NEW"
} >>"$CADDY"
if ! caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1; then
  cp -p "$CADDY.before-$NEW-$stamp" "$CADDY"
  say "Caddy did not accept the new configuration: it is put back, and nothing else was changed"
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile 2>&1 | tail -3 | sed 's/^/  /'
  exit 1
fi
say "Caddy's new configuration is valid (not loaded yet)"

# ─── 1–2. The platform's settings ───────────────────────────────────────────────────────
# The site's build first: only the SITE_NOINDEX setting goes, wherever it stands (it may share a
# line with SITE_URL); a line left with nothing but «export» goes too. Checked before anything
# else is changed: SITE_URL must name the new domain.
sed -i -E "s/$oldre/$NEW/g; s/[[:space:]]*SITE_NOINDEX=[^[:space:];]*//g; /^[[:space:]]*export[[:space:]]*;?[[:space:]]*$/d" "$BUILD"
if ! grep -qE "SITE_URL=[\"']?https://$NEW" "$BUILD" || grep -q SITE_NOINDEX "$BUILD"; then
  cp -p "$BUILD.before-$NEW-$stamp" "$BUILD"
  cp -p "$CADDY.before-$NEW-$stamp" "$CADDY"
  say "the site's build file is not as expected: it and Caddy are put back; nothing was changed"
  exit 1
fi
sed -i "s/$oldre/$NEW/g" "$DEPLOY_ENV"

python3 - "$ENV" "$OLD" "$NEW" <<'PY'
import sys
path, old, new = sys.argv[1:]
keep_old = {"DJANGO_ALLOWED_HOSTS", "DJANGO_CSRF_TRUSTED_ORIGINS", "PUBLIC_SITE_ORIGINS"}
out = []
for line in open(path, encoding="utf-8").read().splitlines():
    key, eq, value = line.partition("=")
    if eq and old in value and key != "DEFAULT_FROM_EMAIL" and not line.startswith("#"):
        quoted = value[:1] in "\"'" and value[-1:] == value[:1]
        raw = value[1:-1] if quoted else value
        moved = raw.replace(old, new)
        if key in keep_old:
            items = [i.strip() for i in moved.split(",") + raw.split(",") if i.strip()]
            if key == "DJANGO_ALLOWED_HOSTS" and f"www.{new}" not in items:
                items.insert(1, f"www.{new}")
            moved = ",".join(dict.fromkeys(items))
        value = f"{value[0]}{moved}{value[0]}" if quoted else moved
        print(f"  env: {key} changed")
    out.append(f"{key}{eq}{value}" if eq else line)
open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
PY
say "1-2/5 settings moved to $NEW (the site will be indexed by search engines)"

# ─── 3. Caddy loads the new configuration ────────────────────────────────────────────────
systemctl reload caddy
say "3/5 Caddy serves $NEW and portal.$NEW; the old addresses redirect"

# ─── 4. Restart, rebuild the site, rebuild the portal ───────────────────────────────────
systemctl restart ecst-api ecst-worker $(systemctl cat ecst-worker-heavy.service >/dev/null 2>&1 && echo ecst-worker-heavy)
# The site's build reads the API at its new address: wait for its certificate first (a build
# that cannot reach the API fails and keeps the old site).
for _ in $(seq 1 36); do
  [ "$(curl -s -o /dev/null -m 10 -w '%{http_code}' "https://portal.$NEW/api/public/health")" = 200 ] && break
  sleep 5
done
touch /opt/ecst/rebuild.flag
say "4/5 API restarted; the site is being rebuilt; building the portal (a few minutes)…"
if ! AUTODEPLOY_FORCE=1 /opt/ecst/bin/autodeploy; then
  say "the portal's build failed: it keeps its old site links until the next deploy"
fi

# ─── 5. Checks ──────────────────────────────────────────────────────────────────────────
check() { # $1 url, $2 expected code, $3 expected redirect prefix (optional)
  local got
  for _ in $(seq 1 24); do
    got=$(curl -s -o /dev/null -m 10 -w '%{http_code} %{redirect_url}' "$1" || true)
    [[ "$got" == "$2"* ]] && [[ -z "${3:-}" || "$got" == *" $3"* ]] && { say "ok    $1 → $got"; return 0; }
    sleep 5
  done
  say "BAD   $1 → $got (expected $2 ${3:-})"
  return 1
}
bad=0
check "https://portal.$NEW/api/public/health" 200 || bad=1
check "https://$NEW/ar/" 200 || bad=1
check "https://portal.$NEW/" 200 || bad=1
check "https://www.$NEW/ar/" 301 "https://$NEW/ar/" || bad=1
check "https://$OLD/ar/" 301 "https://$NEW/ar/" || bad=1
check "https://portal.$OLD/login" 301 "https://portal.$NEW/login" || bad=1
say ""
if [ $bad -eq 0 ]; then
  say "5/5 done: the platform is on https://$NEW (portal https://portal.$NEW)"
  say "    the site's pages take their new addresses when its rebuild ends (about 5 minutes)"
else
  say "5/5 some checks failed (a certificate can take a minute): run the checks again with"
  say "    curl -sI https://$NEW/ar/ | head -1"
fi
