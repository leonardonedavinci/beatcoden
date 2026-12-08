#!/usr/bin/env bash
# Runs on the VPS as `deploy`: bash deploy.sh <sha12> <tarball>
# Unpacks a `git archive` tarball, builds codemusic:<sha12>, switches the container and waits for
# its health check. Rolls back to the previous tag on failure. Keeps the last three releases.
set -euo pipefail
SHA=$1; TAR=$(realpath "$2")
BASE=/home/deploy/codemusic
REL=$BASE/releases/$SHA
COMPOSE=(docker compose -f "$BASE/compose.yaml" --env-file "$BASE/.env")

mkdir -p "$REL"; tar -xzf "$TAR" -C "$REL"
[ -f "$REL/deploy/compose.yaml" ] && install -m 644 "$REL/deploy/compose.yaml" "$BASE/compose.yaml"
docker build -q -t "codemusic:$SHA" "$REL"

PREV=$(sed -n 's/^CODEMUSIC_TAG=//p' "$BASE/.env" 2>/dev/null || true)
# Rewrites only the CODEMUSIC_TAG line, so settings such as CODEMUSIC_PUBLIC_ORIGIN stay in .env.
switch() {
  { grep -v '^CODEMUSIC_TAG=' "$BASE/.env" 2>/dev/null || true; echo "CODEMUSIC_TAG=$1"; } > "$BASE/.env.new"
  mv "$BASE/.env.new" "$BASE/.env"
  "${COMPOSE[@]}" up -d --wait --wait-timeout 90
}

if switch "$SHA"; then
  if [ -n "$PREV" ] && [ "$PREV" != "$SHA" ]; then echo "$PREV" > "$BASE/previous"; fi
  echo "DEPLOYED codemusic:$SHA (previous: ${PREV:-none})"
else
  echo "HEALTHCHECK FAILED for $SHA"
  "${COMPOSE[@]}" logs --tail 50 || true
  if [ -n "$PREV" ]; then switch "$PREV" && echo "ROLLED BACK to $PREV"; fi
  exit 1
fi

# Keep the current release and the two before it.
cd "$BASE/releases"
for old in $(ls -1t | tail -n +4); do
  [ "$old" = "$SHA" ] || [ "$old" = "$PREV" ] && continue
  rm -rf "$old"; docker image rm "codemusic:$old" >/dev/null 2>&1 || true
done
rm -f "$TAR"
docker image prune -f >/dev/null
