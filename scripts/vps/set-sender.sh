#!/usr/bin/env bash
# The address the platform's emails come from (owner, 2026-12-01: «no-reply@eust.edu.sd», verified
# in Brevo, whose SMTP the platform already sends through; the domain carries Brevo's DKIM and
# DMARC records). Sets DEFAULT_FROM_EMAIL in /opt/ecst/env, restarts the API and the worker, and
# sends a test email to the address given second (a sender like no-reply@ has no mailbox to
# receive it). Prints no other setting.
#
#   ssh <server> 'sudo bash -s -- "no-reply <no-reply@eust.edu.sd>" you@example.com' < scripts/vps/set-sender.sh
set -euo pipefail
SENDER="${1:-no-reply <no-reply@eust.edu.sd>}"
TEST_TO="${2:-}"
ENV=/opt/ecst/env
address=$(printf '%s' "$SENDER" | sed -nE 's/.*<([^<>@[:space:]]+@[^<>[:space:]]+\.[a-z]{2,})>[[:space:]]*$/\1/p')
[ -n "$address" ] || { echo "the sender must look like: Name <address@domain> — nothing was changed" >&2; exit 1; }
case "$SENDER" in *\"*|*\$*|*\`*|*\\*) echo "no quotes, \$, backticks or backslashes in the name — nothing was changed" >&2; exit 1 ;; esac

cp -p "$ENV" "$ENV.bak-$(date +%Y%m%d%H%M%S)"
tmp=$(mktemp "$ENV.XXXXXX")
chmod --reference="$ENV" "$tmp"
chown --reference="$ENV" "$tmp"
grep -v '^DEFAULT_FROM_EMAIL=' "$ENV" >"$tmp" || true
printf 'DEFAULT_FROM_EMAIL="%s"\n' "$SENDER" >>"$tmp"
mv "$tmp" "$ENV"
systemctl restart ecst-api ecst-worker $(systemctl cat ecst-worker-heavy.service >/dev/null 2>&1 && echo ecst-worker-heavy)
echo "1/2 the platform's emails now come from: $SENDER"

if [ -z "$TEST_TO" ]; then
  echo "2/2 no test email (give an address after the sender to send one)"
elif sudo -u ecst bash -c 'set -a; . /opt/ecst/env; set +a; cd /opt/ecst/app/backend
  exec /opt/ecst/venv/bin/python manage.py sendtestemail "$1"' _ "$TEST_TO" >/dev/null 2>&1; then
  echo "2/2 a test email was sent to $TEST_TO — check that inbox (and its spam folder)"
else
  echo "2/2 the test email could not be sent: the SMTP service refused it (is $address a verified" >&2
  echo "    sender in Brevo?) — the previous address is in $ENV.bak-*" >&2
  exit 1
fi
