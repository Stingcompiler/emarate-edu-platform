#!/usr/bin/env bash
# Is the platform ready to work? (owner, 2026-11-30: «تأكد من جاهزية النظام للعمل»). Read-only:
# changes nothing, prints no secret (whether a setting is set, never its value), touches only
# ECST. The owner runs it from the repository on his Mac:
#
#   ssh -i ~/.ssh/ovh_vps_ed25519 ubuntu@<server> 'sudo bash -s' < scripts/vps/readiness.sh
#
# Each line starts with ok / BAD / note; the last line counts the BADs.
set -u
bad=0
ok() { printf 'ok    %s\n' "$1"; }
no() { printf 'BAD   %s\n' "$1"; bad=$((bad + 1)); }
note() { printf 'note  %s\n' "$1"; }
part() { printf '\n— %s —\n' "$1"; }
manage() {
  sudo -u ecst bash -c 'set -a; . /opt/ecst/env; set +a; cd /opt/ecst/app/backend
    exec /opt/ecst/venv/bin/python manage.py "$@"' _ "$@"
}

part "services"
for s in ecst-api ecst-worker ecst-worker-heavy caddy postgresql redis-server \
  ecst-site-build.path ecst-site-build.timer ecst-autodeploy.timer ecst-backup.timer; do
  state=$(systemctl is-active "$s" 2>/dev/null)
  [ "$state" = active ] && ok "$s" || no "$s: $state"
done
failed=$(systemctl list-units 'ecst-*' --state=failed --no-legend --plain 2>/dev/null | awk '{print $1}' | xargs)
[ -z "$failed" ] && ok "no failed ECST unit" || no "failed units: $failed"

part "version"
deployed=$(head -c 200 /opt/ecst/deployed/autodeploy 2>/dev/null | tr '\n' ' ')
note "auto-deploy state: ${deployed:-none}"
# Failures before the last successful deploy were fixed by it: only later ones count.
since="-1day"
if [ "$(cut -d' ' -f2 <<<"$deployed")" = deployed ]; then
  at=$(date -d "$(cut -d' ' -f3 <<<"$deployed")" '+%Y-%m-%d %H:%M:%S' 2>/dev/null || true)
  [ -n "$at" ] && [ "$(date -d "$at" +%s)" -gt "$(date -d '1 day ago' +%s)" ] && since="$at"
fi
trouble=$(journalctl -u ecst-autodeploy --since "$since" --no-pager -o cat 2>/dev/null \
  | grep -Ei 'failed|error' | tail -3)
[ -z "$trouble" ] && ok "auto-deploy: no failure since $since" \
  || { no "auto-deploy since $since:"; printf '%s\n' "$trouble" | sed 's/^/      /'; }

part "the API"
host=$(grep '^DJANGO_ALLOWED_HOSTS=' /opt/ecst/env | cut -d= -f2- | tr -d '"' | cut -d, -f1)
code=$(curl -s -o /dev/null -w '%{http_code}' -m 10 -H "Host: $host" -H 'X-Forwarded-Proto: https' \
  http://127.0.0.1:8100/api/public/health)
[ "$code" = 200 ] && ok "health answers 200" || no "health answers $code"
errors=$(journalctl -u ecst-api --since -1day --no-pager -o cat 2>/dev/null | grep -cE 'Traceback|ERROR')
[ "$errors" -eq 0 ] && ok "no API error in the last day" || no "$errors API error lines in the last day (journalctl -u ecst-api)"

part "database"
manage migrate --check >/dev/null 2>&1 && ok "every migration applied" || no "migrations not applied"
if out=$(manage check_data 2>&1); then ok "check_data: every cross-table rule holds"
else no "check_data:"; printf '%s\n' "$out" | grep -E '^BAD' | sed 's/^/      /'; fi
printf '%s\n' "$out" | grep '^note' | sed 's/^note /note  /'
warnings=$(manage check --deploy 2>&1 | grep -cE '^\S+: \(security')
[ "$warnings" -eq 0 ] && ok "check --deploy: no security warning" || no "check --deploy: $warnings security warning(s)"

part "the platform's settings (set or not — never the values)"
manage shell -c '
from datetime import UTC, datetime, timedelta
from django.conf import settings
from django.utils import timezone
from core import backups, offsite
from files.models import DiscardedFile, VideoAsset
from notifications.models import Outbox
def say(good, text): print(("ok    " if good else "BAD   ") + text)
def note(text): print("note  " + text)
say(settings.MEDIA_BACKEND == "bunny", f"files on {settings.MEDIA_BACKEND}")
say(bool(settings.BUNNY_PUBLIC_URL and settings.BUNNY_PULL_ZONE_URL and settings.BUNNY_TOKEN_KEY),
    "Bunny zones and signed links set")
mailer = settings.MAILERS["default"]
mail_ok = bool(mailer.get("OPTIONS", {}).get("host")) or any(getattr(settings, "ANYMAIL", {}).values())
say(mail_ok and "console" not in mailer["BACKEND"] and "locmem" not in mailer["BACKEND"],
    "email sending set (" + mailer["BACKEND"].rsplit(".", 2)[-2] + ")")
say(bool(settings.OPS_ALERT_EMAIL), "OPS_ALERT_EMAIL set (who hears about failures)")
say(bool(settings.BACKUP_ENCRYPTION_KEY), "BACKUP_ENCRYPTION_KEY set")
copies = backups.existing()
if copies:
    stamp = copies[-1].rsplit("-", 1)[-1].split(".", 1)[0]
    when = datetime.strptime(stamp[:15], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
    say(timezone.now() - when < timedelta(days=2), f"{len(copies)} backup(s) kept; newest {copies[-1].split(chr(47))[-1]}")
else:
    say(False, "no backup on the server")
say(offsite.configured(), "off-server copies (R2) set")
status = offsite.status() or {}
if status:
    when = status.get("at", "?")
    say(bool(status.get("ok")), f"last off-server sync at {when}" + ("" if status.get("ok") else " failed"))
stuck = VideoAsset.objects.filter(status="processing", updated_at__lt=timezone.now() - timedelta(hours=2)).count()
say(stuck == 0, f"videos stuck on their way to Bunny: {stuck}")
note(f"deleted files waiting to leave Bunny: {DiscardedFile.objects.count()}")
failed = Outbox.objects.filter(status="failed").count()
pending = Outbox.objects.filter(status="pending", created_at__lt=timezone.now() - timedelta(hours=1)).count()
say(failed == 0 and pending == 0, f"messages: {failed} failed, {pending} waiting over an hour")
' 2>&1 | grep -E '^(ok|BAD|note) ' || no "the settings check could not run"

part "the worker's schedule (beat)"
# Beat may run inside the worker or as its own service; either way the exams' minute task
# (close_expired_attempts, every 60 s) reaches the worker — the surest sign the schedule runs.
got=$(journalctl -u ecst-worker --since -10min --no-pager -o cat 2>/dev/null \
  | grep -c 'close_expired_attempts.*received')
[ "$got" -gt 0 ] && ok "schedule runs: the minute task arrived $got times in 10 minutes" \
  || no "schedule: the minute task did not arrive in 10 minutes (is beat running?)"

part "Bunny (a small probe file written, read, deleted)"
manage check_bunny_storage >/dev/null 2>&1 && ok "both zones and both pull zones work" || no "check_bunny_storage failed"

part "disk and memory"
use=$(df --output=pcent / | tail -1 | tr -dc 0-9)
[ "$use" -lt 85 ] && ok "disk ${use}% used" || no "disk ${use}% used"
free -h | awk '/^Mem:/ {print "note  memory: " $3 " used of " $2}'
du -sh /opt/ecst/media 2>/dev/null | awk '{print "note  /opt/ecst/media (the old local copy + backups): " $1}'

printf '\n%s\n' "$([ $bad -eq 0 ] && echo 'READY: nothing BAD' || echo "$bad BAD — see above")"
