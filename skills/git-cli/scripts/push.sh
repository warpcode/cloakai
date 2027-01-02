#!/usr/bin/env bash
# push.sh
# Safely pushes local commits to upstream remote with preflight verification and Markdown summary.

set -euo pipefail
export PAGER=cat

show_help() {
  cat <<'EOF'
Usage:
  push.sh [options] [remote] [branch]

Arguments:
  remote                 Remote repository name (default: tracking remote or 'origin')
  branch                 Branch name to push to (default: tracking branch or current branch)

Options:
  -h, --help             Show this help message and exit
  -n, --dry-run          Report commits that would be pushed without pushing
  --force-with-lease     Allow safe force push with lease (requires explicit flag)
  --raw                  Output porcelain branch status summary only

Description:
  1. Validates git repo and verifies not in detached HEAD.
  2. Resolves remote and target branch.
  3. Checks ahead commit count.
  4. If ahead > 0, lists commits to be pushed and pushes them cleanly.
  5. Emits a concise Markdown summary of the push result.
EOF
}

err() {
  echo "[$(date +'%Y-%m-%dT%H:%M:%S%z')]: $*" >&2
}

DRY_RUN=0
RAW_OUTPUT=0
FORCE_FLAG=""
REMOTE_ARG=""
BRANCH_ARG=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)
      show_help
      exit 0
      ;;
    -n|--dry-run)
      DRY_RUN=1
      shift
      ;;
    --force-with-lease)
      FORCE_FLAG="--force-with-lease"
      shift
      ;;
    --raw)
      RAW_OUTPUT=1
      shift
      ;;
    *)
      if [[ -z "$REMOTE_ARG" ]]; then
        REMOTE_ARG="$1"
        shift
      elif [[ -z "$BRANCH_ARG" ]]; then
        BRANCH_ARG="$1"
        shift
      else
        echo "Error: Unknown argument '$1'" >&2
        show_help >&2
        exit 1
      fi
      ;;
  esac
done

if ! command -v git >/dev/null 2>&1; then
  err "git is not installed or not in PATH."
  exit 1
fi

if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  err "Not inside a git work tree."
  exit 1
fi

CURRENT_BRANCH="$(git branch --show-current 2>/dev/null || true)"
if [[ -z "$CURRENT_BRANCH" ]]; then
  err "Detached HEAD detected. Please checkout a branch before pushing."
  exit 1
fi

UPSTREAM="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"

if [[ -n "$REMOTE_ARG" ]]; then
  REMOTE="$REMOTE_ARG"
elif [[ -n "$UPSTREAM" ]]; then
  REMOTE="${UPSTREAM%%/*}"
else
  REMOTE="origin"
fi

if [[ -n "$BRANCH_ARG" ]]; then
  TARGET_BRANCH="$BRANCH_ARG"
elif [[ -n "$UPSTREAM" ]]; then
  TARGET_BRANCH="${UPSTREAM#*/}"
else
  TARGET_BRANCH="$CURRENT_BRANCH"
fi

REMOTE_REF="${REMOTE}/${TARGET_BRANCH}"

if [[ "$RAW_OUTPUT" -eq 1 ]]; then
  git status --porcelain=v2 --branch
  exit 0
fi

REMOTE_EXISTS=0
if git rev-parse --verify -q "refs/remotes/${REMOTE_REF}" >/dev/null 2>&1; then
  REMOTE_EXISTS=1
fi

if [[ "$REMOTE_EXISTS" -eq 1 ]]; then
  COMMIT_LOG="$(
    git log "refs/remotes/${REMOTE_REF}..HEAD" --oneline 2>/dev/null || true
  )"
  if [[ -n "$COMMIT_LOG" ]]; then
    AHEAD="$(printf '%s\n' "$COMMIT_LOG" | wc -l | tr -d ' ')"
  else
    AHEAD=0
  fi
else
  COMMIT_LOG="$(
    git log HEAD --not --remotes="${REMOTE}" --oneline 2>/dev/null || true
  )"
  if [[ -n "$COMMIT_LOG" ]]; then
    AHEAD="$(printf '%s\n' "$COMMIT_LOG" | wc -l | tr -d ' ')"
  else
    COMMIT_LOG=""
    AHEAD=0
  fi
fi

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "# Git Push (Dry Run)"
  echo ""
  echo "| Property | Value |"
  echo "|---|---|"
  echo "| Current Branch | \`$CURRENT_BRANCH\` |"
  echo "| Destination | \`$REMOTE_REF\` |"
  if [[ "$REMOTE_EXISTS" -eq 0 ]]; then
    echo "| Remote Ref | New remote branch |"
  fi
  echo "| Commits to Push | $AHEAD |"
  if [[ -n "$COMMIT_LOG" ]]; then
    echo ""
    echo "**Commits to be pushed:**"
    printf '%s\n' "$COMMIT_LOG" | sed 's/^/- /'
  elif [[ "$REMOTE_EXISTS" -eq 0 ]]; then
    echo ""
    echo "No new commits (creates new remote branch at current HEAD)."
  fi
  exit 0
fi

if [[ "$REMOTE_EXISTS" -eq 1 && "$AHEAD" -eq 0 ]]; then
  echo "# Git Push"
  echo ""
  echo "Branch \`$CURRENT_BRANCH\` is already up to date with \`$REMOTE_REF\`. Nothing to push."
  exit 0
fi

PUSH_ARGS=()
if [[ -n "$FORCE_FLAG" ]]; then
  PUSH_ARGS+=("$FORCE_FLAG")
fi
if [[ "$REMOTE_EXISTS" -eq 0 ]]; then
  PUSH_ARGS+=(-u)
fi
PUSH_ARGS+=("$REMOTE" "${CURRENT_BRANCH}:${TARGET_BRANCH}")

git push "${PUSH_ARGS[@]}"

echo ""
echo "# Git Push Summary"
echo ""
echo "| Property | Value |"
echo "|---|---|"
echo "| Branch | \`$CURRENT_BRANCH\` |"
echo "| Destination | \`$REMOTE_REF\` |"
if [[ "$REMOTE_EXISTS" -eq 0 ]]; then
  echo "| Remote Ref | New remote branch (upstream set with -u) |"
fi
echo "| Commits Pushed | $AHEAD |"
if [[ -n "$COMMIT_LOG" ]]; then
  echo ""
  echo "**Pushed Commits:**"
  printf '%s\n' "$COMMIT_LOG" | sed 's/^/- /'
elif [[ "$REMOTE_EXISTS" -eq 0 ]]; then
  echo ""
  echo "No new commits (created new remote branch at current HEAD)."
fi
echo ""
echo "Successfully pushed \`$CURRENT_BRANCH\` to \`$REMOTE_REF\`."
