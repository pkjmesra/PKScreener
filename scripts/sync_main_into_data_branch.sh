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

log() { echo "[sync-main->${TARGET}] $*"; }

protected_changes() {
  # Staged changes that alter an existing protected file (anything but "A").
  git diff --cached --no-renames --name-status HEAD -- "${PROTECTED[@]}" | grep -vE '^A[[:space:]]' || true
}

restore_protected() {
  local p
  for p in "${PROTECTED[@]}"; do
    git ls-tree -r -z --name-only HEAD -- "$p" | xargs -0 -r git checkout HEAD -- 2>/dev/null || true
  done
}

resolve_unmerged() {
  # -X theirs settles content conflicts; what is left are modify/delete and
  # add/add style conflicts. Decide them per the policy above.
  local f
  while IFS= read -r -d '' f; do
    case "$f" in
      results/*|actions-data-download/*)
        if git cat-file -e "HEAD:$f" 2>/dev/null; then
          git checkout HEAD -- "$f"
        else
          git checkout MERGE_HEAD -- "$f" 2>/dev/null || git rm -q -f -- "$f"
        fi ;;
      *)
        if git cat-file -e "MERGE_HEAD:$f" 2>/dev/null; then
          git checkout MERGE_HEAD -- "$f"
        else
          git rm -q -f -- "$f"
        fi ;;
    esac
  done < <(git diff --name-only -z --diff-filter=U)
}

attempt() {
  git reset -q --hard "$REMOTE/$TARGET"
  git clean -fdq
  if git merge-base --is-ancestor "$MAIN_REF" HEAD; then
    log "already contains $MAIN_REF - nothing to do"
    return 2
  fi
  # OTP metadata has its own record-level merge driver in .gitattributes. It is
  # a protected file, so the branch copy always wins; "true" keeps ours.
  git config merge.otpmeta.driver true
  git merge "$MAIN_REF" -X theirs --no-commit --no-ff >/dev/null 2>&1 || true
  resolve_unmerged
  restore_protected
  if [ -n "$(git diff --name-only --diff-filter=U)" ]; then
    log "ERROR: unresolved conflicts remain"; git status --short | head -20; return 1
  fi
  local bad; bad="$(protected_changes)"
  if [ -n "$bad" ]; then
    log "ERROR: merge would alter protected files:"; echo "$bad"; return 1
  fi
  git -c user.name="${GIT_AUTHOR_NAME:-github-actions}" \
      -c user.email="${GIT_AUTHOR_EMAIL:-github-actions@users.noreply.github.com}" \
      commit -q -m "Sync ${MAIN_REF#${REMOTE}/} into ${TARGET} (results/ and actions-data-download/ preserved)"
  # Final proof, after the commit: nothing the branch had there was changed.
  local after; after="$(git diff --no-renames --name-status "$REMOTE/$TARGET" HEAD -- "${PROTECTED[@]}" | grep -vE '^A[[:space:]]' || true)"
  if [ -n "$after" ]; then
    log "ERROR: committed merge altered protected files:"; echo "$after"; return 1
  fi
  return 0
}

for i in $(seq 1 "$MAX_TRIES"); do
  git fetch -q "$REMOTE" "$TARGET"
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
