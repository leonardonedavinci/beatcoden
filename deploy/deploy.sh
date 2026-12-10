#!/usr/bin/env bash
# Runs on the VPS as `deploy`: bash deploy.sh <sha12> <tarball>
# Unpacks a `git archive` tarball, builds codemusic:<sha12>, switches the container and waits for
# its health check. The active .env selects both the image and its Compose file.
set -euo pipefail
SHA=$1; TAR=$(realpath "$2")
BASE=$HOME/codemusic
REL=$BASE/releases/$SHA
cd "$BASE"
exec 9>.deploy.lock
flock -x 9
unset CODEMUSIC_TAG COMPOSE_FILE
COMPOSE=(docker compose --project-directory "$BASE" -p codemusic)
start_healthy() {
  "${COMPOSE[@]}" --env-file "$1" up -d --remove-orphans --wait --wait-timeout 90 &&
    curl -fsS --max-time 5 http://127.0.0.1:8000/healthz >/dev/null
}

touch .env
PREV=$(sed -n 's/^CODEMUSIC_TAG=//p' .env)
candidate=$(mktemp "$BASE/.env.XXXXXX")
trap 'rm -f "$candidate"' EXIT

stage_release() {
  awk '!/^(CODEMUSIC_TAG|COMPOSE_FILE)=/' .env > "$candidate" &&
    printf 'CODEMUSIC_TAG=%s\nCOMPOSE_FILE=%s\n' "$1" "$BASE/releases/$1/deploy/compose.yaml" >> "$candidate"
}

restore_active() {
  # Older deploy.sh could leave the root manifest from a rejected build.
  # Prefer the archived copy belonging to the recorded image on those hosts.
  if ! grep -q '^COMPOSE_FILE=' .env && [ -f "$BASE/releases/$PREV/deploy/compose.yaml" ]; then
    stage_release "$PREV" && start_healthy "$candidate" && mv "$candidate" .env
  else
    start_healthy .env
  fi
}

if [ "$PREV" = "$SHA" ]; then
  # A retry must not rebuild the image or overwrite the manifest currently serving traffic.
  restore_active
  rm -f "$TAR"
  echo "HEALTHY codemusic:$SHA"
  exit 0
fi

mkdir -p "$REL"
tar -xzf "$TAR" -C "$REL"
test -f "$REL/deploy/compose.yaml"
docker build -q -t "codemusic:$SHA" "$REL"

stage_release "$SHA"

if start_healthy "$candidate" && mv "$candidate" .env; then
  if [ -n "$PREV" ]; then echo "$PREV" > "$BASE/previous"; fi
  echo "DEPLOYED codemusic:$SHA (previous: ${PREV:-none})"
else
  echo "HEALTHCHECK FAILED for $SHA"
  "${COMPOSE[@]}" --env-file "$candidate" logs --tail 50 || true
  if [ -n "$PREV" ]; then
    if restore_active; then
      echo "ROLLED BACK to $PREV"
    else
      echo "ROLLBACK FAILED for $PREV" >&2
    fi
  fi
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
