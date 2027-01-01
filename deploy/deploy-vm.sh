#!/usr/bin/env bash
set -euo pipefail

# Runs as the service account of a dedicated, trusted VM runner.
: "${ZUNO_DEPLOY_PATH:?Set the ZUNO_DEPLOY_PATH repository variable}"
: "${ZUNO_DEPLOY_BRANCH:?Set the deployment branch}"
: "${ZUNO_DEPLOY_TOKEN:?GitHub Actions read token required}"
: "${GITHUB_REPOSITORY:?GitHub repository required}"
: "${GITHUB_SHA:?Tested revision required}"

cd "$ZUNO_DEPLOY_PATH"
test -f .env || { echo "Missing server-side .env" >&2; exit 1; }
test "$(git branch --show-current)" = "$ZUNO_DEPLOY_BRANCH" || {
  echo "The VM checkout must be on branch $ZUNO_DEPLOY_BRANCH" >&2; exit 1;
}
test -z "$(git status --porcelain)" || {
  echo "VM checkout has uncommitted or untracked changes; refusing to overwrite them." >&2; exit 1;
}

origin="$(git remote get-url origin)"
case "$origin" in
  "https://github.com/${GITHUB_REPOSITORY}.git"|"https://github.com/${GITHUB_REPOSITORY}"|"git@github.com:${GITHUB_REPOSITORY}.git"|"git@github.com:${GITHUB_REPOSITORY}") ;;
  *) echo "The VM checkout origin does not match this GitHub repository" >&2; exit 1 ;;
esac
unset origin

compose=(sudo -n docker compose -f compose.yaml)
case "${ZUNO_DEPLOY_MODE:-http}" in
  http) ;;
  https) compose+=(-f compose.https.yaml) ;;
  *) echo "ZUNO_DEPLOY_MODE must be http or https" >&2; exit 1 ;;
esac
sudo -n docker info >/dev/null || {
  echo "The runner cannot access Docker non-interactively; check VM permissions." >&2; exit 1;
}

# Use a short-lived, read-only workflow token rather than storing a personal
# token, interactive Git credentials or SSH secrets on the deployment machine.
auth="$(printf 'x-access-token:%s' "$ZUNO_DEPLOY_TOKEN" | base64 -w0)"
printf '::add-mask::%s\n' "$auth"
GIT_CONFIG_COUNT=1 \
GIT_CONFIG_KEY_0='http.https://github.com/.extraheader' \
GIT_CONFIG_VALUE_0="Authorization: Basic $auth" \
GIT_TERMINAL_PROMPT=0 \
  git fetch --no-tags "https://github.com/${GITHUB_REPOSITORY}.git" "refs/heads/${ZUNO_DEPLOY_BRANCH}"
unset auth ZUNO_DEPLOY_TOKEN

# Only deploy the exact commit that passed CI. A newer push gets its own run.
if [[ "$(git rev-parse FETCH_HEAD)" != "$GITHUB_SHA" ]]; then
  echo "Skipping superseded deployment; the remote branch has advanced."
  exit 0
fi

# Refuse divergence instead of resetting or overwriting the VM checkout.
git merge-base --is-ancestor HEAD "$GITHUB_SHA" || {
  echo "VM checkout is ahead of or diverged from the tested commit." >&2; exit 1;
}
git merge --ff-only "$GITHUB_SHA"
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"

"${compose[@]}" config --quiet
# Build first so a failed build does not interrupt the existing containers.
"${compose[@]}" build
if ! "${compose[@]}" up -d --no-build --wait --wait-timeout 180; then
  "${compose[@]}" ps
  # Production logs may contain user identifiers. Inspect them on the VM.
  echo "Deployment did not become healthy; inspect Docker Compose logs on the VM." >&2
  exit 1
fi

# Test via the internal Nginx listener; works in HTTP and HTTPS configurations
# without weakening Caddy authentication or needing a public endpoint.
"${compose[@]}" exec -T frontend wget -q -O /dev/null http://127.0.0.1/
"${compose[@]}" exec -T frontend wget -q -O /dev/null http://127.0.0.1/favicon.svg
"${compose[@]}" exec -T frontend wget -q -O /dev/null http://127.0.0.1/health
"${compose[@]}" ps
echo "Deployment complete: $GITHUB_SHA"
