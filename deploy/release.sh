#!/usr/bin/env bash
# Runs on a developer machine from the repo root: bash deploy/release.sh [ref]
# Ships the committed tree of <ref> (default origin/master) to the VPS and runs deploy.sh there.
set -euo pipefail
REF=${1:-origin/master}
HOST=${CODEMUSIC_HOST:?set CODEMUSIC_HOST=deploy@<server ip>}
URL=${CODEMUSIC_URL:?set CODEMUSIC_URL=https://<host>}

git fetch -q origin
SHA=$(git rev-parse --short=12 "$REF^{commit}")
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
git -c core.autocrlf=false archive --format=tar.gz -o "$TMP/codemusic-$SHA.tar.gz" "$SHA"

incoming=$(ssh "$HOST" "mkdir -p codemusic/incoming && mktemp codemusic/incoming/$SHA.XXXXXXXX")
scp -q "$TMP/codemusic-$SHA.tar.gz" "$HOST:$incoming"
# Use this runner even for older refs: it knows how to restore the current release layout.
ssh "$HOST" "bash -s -- '$SHA' '$incoming'" < "$(dirname "$0")/deploy.sh"

curl -fsS "$URL/healthz"; echo
