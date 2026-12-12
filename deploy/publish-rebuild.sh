#!/usr/bin/env bash
# publish-rebuild.sh — publish approved content to the DB, then rebuild the static site.
#
#   publish  : renders approved blog/newsletter/episodes into the DB + pushes newsletter campaigns
#   rebuild  : builds the site from the DB (Astro) in a staging folder, then syncs it into web/dist;
#              nginx serves it live, no restart needed
#
# One-off jobs run as ephemeral Swarm services because BoosterBot_Network is not attachable.
# Usage:  bash deploy/publish-rebuild.sh            (publish + rebuild)
#         bash deploy/publish-rebuild.sh rebuild    (rebuild only)
#         bash deploy/publish-rebuild.sh publish    (publish only)
# NOTE: no `set -e` — the swarm_run helper intentionally runs commands that may return
# non-zero (e.g. removing a not-yet-existing service); it reports failures via its return code,
# which we check explicitly below.
set -uo pipefail
REPO=/root/vaccaricode_podcast
cd "$REPO"
source deploy/swarm-run.sh

STEP="${1:-all}"
IMG=boosternews/pipeline:local

do_publish() {
  echo "==> publish --all"
  swarm_run bn-publish -- --env-file "$REPO/.env" "$IMG" python -m boosternews publish --all
}

# The site is built into web/build/site (staging, gitignored) and only a complete build is copied
# into web/dist, which nginx serves. Astro empties its output folder first, so building straight
# into web/dist took the live site down for a moment on every rebuild.
STAGE="$REPO/web/build/site"
LIVE="$REPO/web/dist"
LOCK=/run/lock/boosternews-webbuild.lock

do_rebuild() {
  # One rebuild at a time: the 5-min cron, rebuild-watch and redeploy share the bn-webbuild name.
  exec 9>"$LOCK"
  flock -w 900 9 || { echo "another rebuild is still running — giving up" >&2; return 1; }

  echo "==> build static site (Astro -> staging)"
  swarm_run bn-webbuild -- \
    --env-file "$REPO/.env" \
    --mount type=bind,src="$REPO/web",dst=/web \
    --workdir /web \
    node:22-alpine sh -c "rm -rf build/site && npm install --no-audit --no-fund && npx astro build --outDir ./build/site && npx pagefind --site build/site" \
    || { echo "build failed — live site left untouched" >&2; return 1; }

  local f
  for f in index.html en/index.html rss.xml pagefind/pagefind.js; do
    [ -s "$STAGE/$f" ] || { echo "build incomplete ($f missing) — live site left untouched" >&2; return 1; }
  done

  # Sync in place (web/dist is bind-mounted, so the directory itself must not be replaced):
  # assets first, then pages, then delete what is gone. Unchanged files keep their mtime.
  echo "==> sync staging -> web/dist"
  rsync -rlp --checksum --delay-updates --exclude='*.html' "$STAGE/" "$LIVE/" \
    && rsync -rlp --checksum --delay-updates "$STAGE/" "$LIVE/" \
    && rsync -rlp --checksum --delete "$STAGE/" "$LIVE/"
}

case "$STEP" in
  publish) do_publish ;;
  rebuild) do_rebuild ;;
  all)     do_publish || { echo "publish failed — skipping rebuild" >&2; exit 1; }; do_rebuild ;;
  *) echo "usage: $0 [all|publish|rebuild]" >&2; exit 2 ;;
esac
rc=$?
[ $rc -eq 0 ] && echo "==> done ($STEP). Live at https://tiagovaccari.com" || echo "==> FAILED ($STEP), exit $rc" >&2
exit $rc
