#!/usr/bin/env bash
# Runs on the VPS as root: bash ufw-cloudflare.sh
# Opens 80/443 only to Cloudflare's published IP ranges, so nobody can reach the origin around the
# proxy. Safe to rerun: adds new ranges, drops ranges Cloudflare no longer lists, and removes any
# rule that opens 80/443 to everyone. SSH is not touched. Installed as a weekly cron job.
set -euo pipefail
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

fetch() { curl -fsS --max-time 20 "https://www.cloudflare.com/$1" | tr -d '\r' | awk 'NF'; }
fetch ips-v4 > "$TMP/v4"
fetch ips-v6 > "$TMP/v6"
cat "$TMP/v4" "$TMP/v6" > "$TMP/all"

# Refuse to touch the firewall if the lists look wrong.
if [ "$(wc -l < "$TMP/v4")" -lt 5 ] || [ "$(wc -l < "$TMP/v6")" -lt 3 ]; then
  echo "Cloudflare IP lists are too short; firewall left unchanged" >&2; exit 1
fi
if grep -qvE '^[0-9a-f:.]+/[0-9]{1,3}$' "$TMP/all"; then
  echo "Unexpected line in the Cloudflare IP lists; firewall left unchanged" >&2; exit 1
fi

while read -r cidr; do
  ufw allow proto tcp from "$cidr" to any port 80,443 comment cloudflare >/dev/null
done < "$TMP/all"

# Drop ranges Cloudflare no longer publishes.
ufw status | awk '$1 == "80,443/tcp" && /# cloudflare/ {print $3}' | sort -u | while read -r cidr; do
  grep -qxF "$cidr" "$TMP/all" || ufw delete allow proto tcp from "$cidr" to any port 80,443 >/dev/null
done

# Close 80/443 to everyone else (removes both the IPv4 and IPv6 rules).
for port in 80/tcp 443/tcp; do
  ufw status | grep -qE "^$port +ALLOW +Anywhere" && ufw delete allow "$port" >/dev/null
done

echo "80/443 open to $(wc -l < "$TMP/all") Cloudflare ranges"
