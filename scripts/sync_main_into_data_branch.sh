#!/usr/bin/env bash
# Merge `main` into a data branch (SubData / actions-data-download) WITHOUT ever
# losing what the branch keeps under results/ and actions-data-download/.
#
# Policy
#   * Source files (everything outside the protected paths): main wins.
#   * Protected paths (results/, actions-data-download/): the branch's own
#     version always wins. Files the branch has there are never modified,
#     deleted or renamed by the merge. New files main adds there are kept.
#   * Nothing is force-pushed. A rejected push is retried on a fresh merge.
#
# Usage (run inside a checkout of the TARGET branch):
#   sync_main_into_data_branch.sh <target-branch> [main-ref=origin/main] [remote=origin]
# Env:
#   PK_SYNC_NO_PUSH=1   do everything except the final push (used by tests)
#   PK_SYNC_MAX_TRIES   push attempts (default 4)
set -euo pipefail

TARGET="${1:?target branch required}"
MAIN_REF="${2:-origin/main}"
REMOTE="${3:-origin}"
PROTECTED=(results actions-data-download)
MAX_TRIES="${PK_SYNC_MAX_TRIES:-4}"
MAIN_BRANCH="${MAIN_REF#${REMOTE}/}"

log() { echo "[sync-main->${TARGET}] $*"; }

fetch_refs() {
  # actions/checkout configures a narrow fetch refspec, so "origin/main" may not
  # exist as a remote-tracking ref. Create both refs explicitly.
  git fetch -q "$REMOTE" "+refs/heads/$TARGET:refs/remotes/$REMOTE/$TARGET" \
                         "+refs/heads/$MAIN_BRANCH:refs/remotes/$REMOTE/$MAIN_BRANCH" || return 1
  git rev-parse -q --verify "$MAIN_REF^{commit}" >/dev/null || { log "ERROR: $MAIN_REF does not resolve"; return 1; }
  git rev-parse -q --verify "$REMOTE/$TARGET^{commit}" >/dev/null || { log "ERROR: $REMOTE/$TARGET does not resolve"; return 1; }
}

attempt() {
  git reset -q --hard "$REMOTE/$TARGET"
  git clean -fdq

  # Build the result tree directly, so a merge conflict cannot happen at all:
  #   1. start from main's tree                      -> main wins for every source file
  #   2. overlay the branch's own files under the protected paths
  #                                                  -> the branch keeps what it had there
  # Files main adds under the protected paths stay (nothing is lost).
  local idx tree
  idx="$(mktemp)"; rm -f "$idx"
  tree="$(
    export GIT_INDEX_FILE="$idx"
    git read-tree "$MAIN_REF" &&
    git ls-tree -r -z HEAD -- "${PROTECTED[@]}" | git update-index --add --replace -z --index-info &&
    git write-tree
  )" || { log "ERROR: could not build the merged tree"; rm -f "$idx"; return 1; }
  rm -f "$idx"

  if [ "$tree" = "$(git rev-parse 'HEAD^{tree}')" ]; then
    log "already identical to $MAIN_REF outside the protected paths - nothing to do"
    return 2
  fi

  local commit
  commit="$(git -c user.name="${GIT_AUTHOR_NAME:-github-actions}" \
                -c user.email="${GIT_AUTHOR_EMAIL:-github-actions@users.noreply.github.com}" \
                commit-tree "$tree" -p HEAD -p "$MAIN_REF" \
                -m "Sync ${MAIN_BRANCH} into ${TARGET} (results/ and actions-data-download/ preserved)")" \
    || { log "ERROR: commit failed"; return 1; }
  git reset -q --hard "$commit"

  # Proof, on the committed result:
  #   (a) outside the protected paths the branch is exactly main
  local drift
  drift="$(git diff --no-renames --name-only "$MAIN_REF" HEAD -- . ':(exclude)results' ':(exclude)actions-data-download' || true)"
  if [ -n "$drift" ]; then log "ERROR: source differs from $MAIN_REF:"; echo "$drift" | head; return 1; fi
  #   (b) nothing the branch had under the protected paths was modified or deleted
  local after
  after="$(git diff --no-renames --name-status "$REMOTE/$TARGET" HEAD -- "${PROTECTED[@]}" | grep -vE '^A[[:space:]]' || true)"
  if [ -n "$after" ]; then log "ERROR: protected files were altered:"; echo "$after"; return 1; fi
  return 0
}

for i in $(seq 1 "$MAX_TRIES"); do
  fetch_refs || { log "ERROR: fetch failed"; exit 1; }
  rc=0; attempt || rc=$?
  [ "$rc" -eq 2 ] && exit 0
  [ "$rc" -ne 0 ] && exit 1
  if [ "${PK_SYNC_NO_PUSH:-0}" = "1" ]; then log "merged locally (push skipped)"; exit 0; fi
  if git push -q "$REMOTE" "HEAD:refs/heads/$TARGET"; then
    log "pushed"; exit 0
  fi
  log "push rejected (another writer committed); retry $i/$MAX_TRIES on a fresh merge"
  sleep $((i * 3))
done
log "ERROR: could not push after $MAX_TRIES attempts"
exit 1
