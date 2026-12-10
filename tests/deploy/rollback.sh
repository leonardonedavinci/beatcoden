#!/usr/bin/env bash
# Exercise the VPS script against disposable releases and a recording Compose/health probe.
set -euo pipefail
script=$(realpath "${1:-deploy/deploy.sh}")
release=$(dirname "$script")/release.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export HOME="$tmp/home" PATH="$tmp/bin:$PATH" TRACE="$tmp/trace"
base=$HOME/codemusic
old=111111111111
new=222222222222
mkdir -p "$tmp/bin" "$tmp/source/deploy" "$base"
cat > "$tmp/bin/docker" <<'SH'
#!/usr/bin/env bash
set -eu
case "$1" in
  build) [ "${FAIL_BUILD:-0}" = 0 ]; exit ;;
  compose) shift ;;
  *) exit 0 ;;
esac
while [ "$#" -gt 0 ]; do
  case "$1" in
    --env-file) env_file=$2; shift 2 ;;
    -f) file=$2; shift 2 ;;
    --project-directory|-p) shift 2 ;;
    *) break ;;
  esac
done
if [ "$1" = up ]; then
  grep -q '^CODEMUSIC_PUBLIC_ORIGIN=https://example.test$' "$env_file"
  tag=$(sed -n 's/^CODEMUSIC_TAG=//p' "$env_file")
  manifest=$(sed -n 's/^COMPOSE_FILE=//p' "$env_file")
  config=$(cat "${file:-${manifest:-compose.yaml}}")
  echo "up $tag $config $*" >> "$TRACE"
  echo "$config" > "$TRACE.running"
  [ "$config" != invalid-compose ]
fi
SH
cat > "$tmp/bin/curl" <<'SH'
#!/usr/bin/env bash
config=$(cat "$TRACE.running")
echo "probe $config" >> "$TRACE"
[ "$config" != unhealthy ] && [ "${FAIL_PROBE:-0}" = 0 ]
SH
chmod +x "$tmp/bin/"*

archive() {
  echo "$1" > "$tmp/source/deploy/compose.yaml"
  tar -czf "$tmp/$new.tar.gz" -C "$tmp/source" .
}
deploy() { bash "$script" "$new" "$tmp/$new.tar.gz"; }
reject() { if deploy > "$tmp/log" 2>&1; then echo 'Expected deployment to fail'; exit 1; fi; }

# Existing hosts have a root compose.yaml and only the active tag in .env.
echo legacy > "$base/compose.yaml"
printf 'CODEMUSIC_PUBLIC_ORIGIN=https://example.test\nCODEMUSIC_TAG=%s\n' "$old" > "$base/.env"
cp "$base/.env" "$tmp/old.env"
archive invalid-compose
: > "$TRACE"
FAIL_BUILD=1 reject
cmp "$base/.env" "$tmp/old.env"
test "$(cat "$base/compose.yaml")" = legacy
test ! -s "$TRACE"

reject
grep -q "^up $new invalid-compose .*--wait" "$TRACE"
grep -q "^up $old legacy .*--wait" "$TRACE"
grep -qx 'probe legacy' "$TRACE"
grep -q 'ROLLED BACK' "$tmp/log"
cmp "$base/.env" "$tmp/old.env"

archive unhealthy
FAIL_PROBE=1 reject
grep -q 'ROLLBACK FAILED' "$tmp/log"
cmp "$base/.env" "$tmp/old.env"

# A failed older deployment could already have overwritten the root manifest.
mkdir -p "$base/releases/$old/deploy"
echo last-good > "$base/releases/$old/deploy/compose.yaml"
echo invalid-compose > "$base/compose.yaml"
reject
grep -q "^up $old last-good .*--wait" "$TRACE"
grep -qx 'probe last-good' "$TRACE"
grep -qx "COMPOSE_FILE=$base/releases/$old/deploy/compose.yaml" "$base/.env"

archive healthy
deploy
grep -qx "CODEMUSIC_TAG=$new" "$base/.env"
grep -qx 'probe healthy' "$TRACE"
test "$(cat "$base/previous")" = "$old"
cp "$base/.env" "$tmp/healthy.env"
old=$new; new=333333333333
archive unhealthy
: > "$TRACE"
reject
grep -qx 'probe unhealthy' "$TRACE"
grep -q "^up $old healthy .*--wait" "$TRACE"
grep -qx 'probe healthy' "$TRACE"
cmp "$base/.env" "$tmp/healthy.env"

# Retrying the current SHA must leave its known-good image and manifest intact.
new=$old
archive invalid-compose
FAIL_BUILD=1 deploy
test "$(cat "$base/releases/$old/deploy/compose.yaml")" = healthy
cmp "$base/.env" "$tmp/healthy.env"

# Drive the operator entry point with a historical archive that has no deployment runner.
# SSH and SCP operate on the disposable local "server".
cat > "$tmp/bin/ssh" <<'SH'
#!/usr/bin/env bash
cd "$HOME" && bash -c "$2"
SH
cat > "$tmp/bin/scp" <<'SH'
#!/usr/bin/env bash
cp "$2" "$HOME/${3#*:}"
SH
cat > "$tmp/bin/git" <<'SH'
#!/usr/bin/env bash
case "$1" in
  fetch) exit 0 ;;
  rev-parse) echo "$ARCHIVE_TAG" ;;
  -c) test "$3" = archive && cp "$ARCHIVE" "$6" ;;
  *) exit 1 ;;
esac
SH
chmod +x "$tmp/bin/"*
new=444444444444
archive healthy
export ARCHIVE="$tmp/$new.tar.gz" ARCHIVE_TAG="$new"
CODEMUSIC_HOST=local CODEMUSIC_URL=https://example.test bash "$release" historical-ref
grep -qx "CODEMUSIC_TAG=$new" "$base/.env"
test "$(cat "$base/previous")" = "$old"
