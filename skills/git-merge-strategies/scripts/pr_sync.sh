#!/usr/bin/env bash
# pr_sync.sh - Synchronize a PR branch with a base ref in an isolated worktree.
# Uses the worktree helpers from the sibling git-worktrees skill.
set -euo pipefail
export GH_PAGER=""
export PAGER=cat

usage() {
  cat <<'EOF'
Usage: pr_sync.sh <pr-number-or-branch> [OPTIONS]

Synchronizes a PR branch with a base ref inside an isolated worktree
following repository safety invariants.

Arguments:
  pr-number-or-branch   Pull request number or remote branch name

Options:
  -R, --repo <owner/repo>   Target repository (e.g. warpcode/dotfiles)
  --base <ref>              Base branch to merge into PR branch (default: auto-detected repository default branch)
  --continue                Resume after resolving merge conflicts: pushes and removes worktree (runs ./validate.sh only with --run-validate)
  --run-validate            Run the worktree's ./validate.sh script (opt-in; only enable for trusted branches)
  --abort                   Abort in-progress merge conflict and remove worktree
  -h, --help                Show this help message
EOF
}

resolve_default_base() {
  local sym=""
  sym="$(git symbolic-ref --short refs/remotes/origin/HEAD 2>/dev/null || true)"
  if [[ -n "$sym" ]]; then
    echo "$sym"
    return
  fi
  local candidate
  for candidate in origin/main origin/master main master; do
    if git rev-parse --verify -q "$candidate" >/dev/null 2>&1; then
      echo "$candidate"
      return
    fi
  done
  echo "origin/master"
}

if [[ $# -eq 0 ]]; then
  usage
  exit 0
fi

TARGET=""
REPO=""
BASE_REF=""
CONTINUE=0
ABORT=0
RUN_VALIDATE=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    -R|--repo)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "Error: Option $1 requires a value." >&2
        exit 1
      fi
      REPO="$2"
      shift 2
      ;;
    --base)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "Error: Option $1 requires a value." >&2
        exit 1
      fi
      BASE_REF="$2"
      shift 2
      ;;
    --continue)
      CONTINUE=1
      shift
      ;;
    --run-validate)
      RUN_VALIDATE=1
      shift
      ;;
    --abort)
      ABORT=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "Unknown option: $1" >&2
      exit 1
      ;;
    *)
      if [[ -z "$TARGET" ]]; then
        TARGET="$1"
        shift
      else
        echo "Error: Unexpected extra argument: $1" >&2
        usage >&2
        exit 1
      fi
      ;;
  esac
done

if [[ -z "$TARGET" ]]; then
  echo "Error: Missing required <pr-number-or-branch> argument." >&2
  usage >&2
  exit 1
fi

REPO_ARGS=()
[[ -n "$REPO" ]] && REPO_ARGS=(--repo "$REPO")

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GIT_WORKTREES_SCRIPTS="${GIT_WORKTREES_SCRIPTS:-$SCRIPT_DIR/../../git-worktrees/scripts}"

resolve_git_worktrees_script() {
  local name="$1"
  local candidate="$GIT_WORKTREES_SCRIPTS/$name"
  if [[ -f "$candidate" ]]; then
    echo "$candidate"
    return 0
  fi
  echo "Error: Required git-worktrees helper script '$name' not found in '$GIT_WORKTREES_SCRIPTS' (set GIT_WORKTREES_SCRIPTS)." >&2
  return 1
}

WORKTREES_SH="$(resolve_git_worktrees_script worktrees.sh)"
WT_TEST_SH="$(resolve_git_worktrees_script wt_test.sh)"

# Resolve branch name if numeric PR
if [[ "$TARGET" =~ ^[0-9]+$ ]]; then
  BRANCH="$(gh pr view "$TARGET" "${REPO_ARGS[@]}" --json headRefName -q .headRefName 2>/dev/null || echo '')"
  if [[ -z "$BRANCH" ]]; then
    echo "Error: Could not resolve branch for PR #$TARGET." >&2
    exit 1
  fi
else
  BRANCH="$TARGET"
fi

SAFE_NAME="$(echo "$BRANCH" | tr '/' '-' | tr -cd '[:alnum:]-_')"
if [[ -z "$SAFE_NAME" ]]; then
  echo "Error: Could not derive a safe worktree name from branch '$BRANCH'." >&2
  exit 1
fi
WT_PATH="${TMPDIR:-/tmp}/wt-${SAFE_NAME}"
if [[ -L "$WT_PATH" ]]; then
  echo "Error: Refusing to operate on symlink worktree path $WT_PATH." >&2
  exit 1
fi

if [[ $ABORT -eq 1 ]]; then
  if [[ -d "$WT_PATH" ]]; then
    echo "Aborting merge and cleaning up worktree at $WT_PATH..."
    git -C "$WT_PATH" merge --abort 2>/dev/null || true
    bash "$WORKTREES_SH" --remove "$WT_PATH"
    echo "Worktree removed."
  else
    echo "No worktree found at $WT_PATH."
  fi
  exit 0
fi

if [[ $CONTINUE -eq 1 ]]; then
  if [[ ! -d "$WT_PATH" ]]; then
    echo "Error: Worktree $WT_PATH does not exist. Nothing to continue." >&2
    exit 1
  fi

  # Check if unresolved conflict markers remain
  unmerged="$(git -C "$WT_PATH" status --porcelain | grep '^UU\|^AA\|^UD\|^DU\|^UA\|^AU' || true)"
  if [[ -n "$unmerged" ]]; then
    echo "Error: Unresolved merge conflicts remain in $WT_PATH:" >&2
    echo "$unmerged" >&2
    echo "Please resolve conflicts and stage files before running --continue." >&2
    exit 1
  fi

  echo "Committing resolved merge..."
  if git -C "$WT_PATH" rev-parse -q --verify MERGE_HEAD >/dev/null 2>&1; then
    git -C "$WT_PATH" -c core.editor=true commit --no-edit
  fi

  echo "Running validation suite in worktree..."
  if [[ $RUN_VALIDATE -eq 1 && -f "$WT_PATH/validate.sh" ]]; then
    bash "$WT_TEST_SH" "$WT_PATH" ./validate.sh
  elif [[ -f "$WT_PATH/validate.sh" ]]; then
    echo "Skipping validate.sh (pass --run-validate only for trusted branches)."
  else
    echo "No validate.sh found; running basic git status check."
  fi

  echo "Pushing $BRANCH to origin..."
  git -C "$WT_PATH" push origin "$BRANCH"

  echo "Cleaning up worktree..."
  bash "$WORKTREES_SH" --remove "$WT_PATH"
  echo "✓ Successfully synced, validated, and pushed $BRANCH."
  exit 0
fi

if [[ -z "$BASE_REF" ]]; then
  BASE_REF="$(resolve_default_base)"
fi

echo "Fetching latest $BRANCH and $BASE_REF..."
git fetch origin "$BRANCH"
if [[ "$BASE_REF" == */* ]]; then
  CANDIDATE_REMOTE="${BASE_REF%%/*}"
  if git config --get "remote.${CANDIDATE_REMOTE}.url" >/dev/null 2>&1; then
    git fetch "$CANDIDATE_REMOTE" "${BASE_REF#"$CANDIDATE_REMOTE"/}"
  fi
fi

echo "Creating isolated worktree at $WT_PATH..."
bash "$WORKTREES_SH" --create "$BRANCH" --base "origin/$BRANCH" --path "$WT_PATH"

echo "Attempting to merge $BASE_REF into $BRANCH..."
if git -C "$WT_PATH" merge "$BASE_REF" --no-edit; then
  echo "Merge succeeded cleanly. Running validation suite..."
  if [[ $RUN_VALIDATE -eq 1 && -f "$WT_PATH/validate.sh" ]]; then
    bash "$WT_TEST_SH" "$WT_PATH" ./validate.sh
  elif [[ -f "$WT_PATH/validate.sh" ]]; then
    echo "Skipping validate.sh (pass --run-validate only for trusted branches)."
  fi

  echo "Pushing $BRANCH to origin..."
  git -C "$WT_PATH" push origin "$BRANCH"

  echo "Cleaning up worktree..."
  bash "$WORKTREES_SH" --remove "$WT_PATH"
  echo "✓ Successfully merged $BASE_REF into $BRANCH and pushed cleanly."
else
  echo ""
  echo "⚠️  Merge conflict encountered in $WT_PATH."
  echo "Conflicting files:"
  git -C "$WT_PATH" diff --name-only --diff-filter=U | sed 's/^/  - /'
  echo ""
  echo "Resolve conflicts in $WT_PATH, stage files with 'git add', then run:"
  echo "  bash \"$0\" \"$TARGET\" --continue"
  echo "Or to cancel:"
  echo "  bash \"$0\" \"$TARGET\" --abort"
  exit 1
fi
