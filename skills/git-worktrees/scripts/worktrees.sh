#!/usr/bin/env bash
#
# Worktree overview: list worktrees, detect stale ones (branch pruned/gone),
# prune stale administrative data, remove a worktree (with --remove <path>),
# or create an isolated worktree (with --create <branch>).
#
# Usage: ./worktrees.sh [--create <branch>] [--base <ref>] [--path <dir>] [--no-fetch]
#                       [--remove <path>] [--prune] [--raw|--raw-output]

set -euo pipefail
export PAGER=cat

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

err() {
  echo "[$(date +'%Y-%m-%dT%H:%M:%S%z')]: $*" >&2
}

print_usage() {
  cat <<'USAGE_EOF'
Usage: ./worktrees.sh [options]

Options:
  --create <branch>  Create isolated worktree for branch and merge base ref
  --base <ref>       Base ref to merge during --create (dynamically detected if omitted)
  --path <dir>       Custom directory for --create
                     (default: ${TMPDIR:-/tmp}/wt-<slug>.XXXXXX)
  --no-fetch         Skip remote fetch during --create
  --remove <path>    Remove the specified worktree path (git worktree remove)
  --prune            Prune stale worktree administrative data (git worktree prune)
  --raw, --raw-output Output raw worktree list (git worktree list --porcelain)
  -C, --repo <dir>   Path to git repository (default: current directory)
  -h, --help         Show this help message
USAGE_EOF
}

#######################################
# Create an isolated worktree for a branch and merge base.
#######################################
create_worktree() {
  local branch="$1"
  local base="$2"
  local target_dir="$3"
  local do_fetch="$4"
  local base_fetched="${5:-no}"

  if [[ -z "${branch}" ]]; then
    err "Branch name required for --create."
    exit 1
  fi

  if [[ "${do_fetch}" == "yes" ]] && git remote | grep -q "^origin$"; then
    git fetch origin "${branch}" 2>/dev/null || true
    if [[ "${base_fetched}" != "yes" ]]; then
      local base_remote="${base#origin/}"
      git fetch origin "${base_remote}" 2>/dev/null || true
    fi
  fi

  if [[ -z "${target_dir}" ]]; then
    local slug
    slug="$(echo "${branch}" | tr '/' '-' | tr -cd '[:alnum:]-_')"
    target_dir="$(mktemp -d "${TMPDIR:-/tmp}/wt-${slug}.XXXXXX")"
  elif [[ -L "${target_dir}" ]]; then
    err "Refusing to use symlink target directory: ${target_dir}"
    exit 1
  elif [[ -d "${target_dir}" ]]; then
    err "Target directory already exists: ${target_dir}"
    exit 1
  fi

  local out=""
  local add_status=0
  if git rev-parse --verify --quiet "refs/heads/${branch}" >/dev/null; then
    out="$(git worktree add -- "${target_dir}" "${branch}" 2>&1)" \
      || add_status=$?
  elif git rev-parse --verify --quiet "refs/remotes/origin/${branch}" \
    >/dev/null; then
    out="$(git worktree add -b "${branch}" -- "${target_dir}" \
      "origin/${branch}" 2>&1)" || add_status=$?
  else
    out="$(git worktree add -b "${branch}" -- "${target_dir}" \
      "${base}" 2>&1)" || add_status=$?
  fi

  if [[ ${add_status} -ne 0 ]]; then
    err "git worktree add failed: ${out}"
    exit 1
  fi

  if git -C "${target_dir}" -c core.editor=true merge --no-edit "${base}" >/dev/null 2>&1; then
    echo "# Worktree Created: Success"
    echo ""
    echo "Worktree ready at: ${target_dir}"
    echo "Branch '${branch}' cleanly merged '${base}'."
    exit 0
  else
    echo "# Worktree Created: Conflict Detected"
    echo ""
    echo "Worktree ready at: ${target_dir}"
    echo "Merge conflict encountered while merging '${base}' into '${branch}'."
    echo ""
    echo "### Conflicting Files:"
    git -C "${target_dir}" diff --name-only --diff-filter=U | sed 's/^/  - /'
    echo ""
    echo "Resolve conflicts inside '${target_dir}', run tests, commit, then remove with:"
    echo "  worktrees.sh --remove ${target_dir}"
    exit 2
  fi
}

#######################################
# Detect stale worktrees from the porcelain listing.
# Outputs:
#   Paths of stale worktrees, one per line.
#######################################
get_stale_worktrees() {
  local path=""
  local stale="no"
  while IFS= read -r line; do
    case "${line}" in
      worktree*)
        path="${line#worktree }"
        stale="no"
        ;;
      prunable*|*"(gone)"*)
        stale="yes"
        ;;
      "")
        if [[ "${stale}" == "yes" ]]; then
          echo "${path}"
        fi
        path=""
        stale="no"
        ;;
    esac
  done < <(git worktree list --porcelain 2>/dev/null)
  # Flush the last entry
  if [[ "${stale}" == "yes" && -n "${path}" ]]; then
    echo "${path}"
  fi
}

#######################################
# Validate a required ref option value (rejects empty or leading '-').
# Arguments:
#   $1 - Option name.
#   $2 - Has-next flag ("yes" or "no").
#   $3 - Candidate value.
#######################################
require_ref_value() {
  local flag="$1"
  local has_next="$2"
  local val="$3"
  if [[ "${has_next}" != "yes" || -z "${val}" ]]; then
    err "Option ${flag} requires a value."
    exit 1
  fi
  if [[ "${val}" == -* ]]; then
    err "Option ${flag} value cannot start with '-': ${val}"
    exit 1
  fi
}

#######################################
# Validate a required filesystem path option value (allows leading '-').
# Arguments:
#   $1 - Option name.
#   $2 - Has-next flag ("yes" or "no").
#   $3 - Candidate value.
#######################################
require_path_value() {
  local flag="$1"
  local has_next="$2"
  local val="$3"
  if [[ "${has_next}" != "yes" || -z "${val}" ]]; then
    err "Option ${flag} requires a value."
    exit 1
  fi
}

#######################################
# Normalize a relative path starting with '-' by prefixing './'.
# Arguments:
#   $1 - Filesystem path.
# Outputs:
#   Normalized path.
#######################################
normalize_path() {
  local val="$1"
  if [[ "${val}" == -* ]]; then
    echo "./${val}"
  else
    echo "${val}"
  fi
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

main() {
  local action=""
  local target=""
  local create_branch=""
  local base_ref=""
  local target_path=""
  local do_fetch="yes"
  local prune="no"
  local raw="no"
  local repo_dir=""

  local args=("$@")
  local i=0
  local has_next="no"
  local next_val=""
  while (( i < ${#args[@]} )); do
    has_next="no"
    next_val=""
    if (( i + 1 < ${#args[@]} )); then
      has_next="yes"
      next_val="${args[$((i + 1))]}"
    fi
    case "${args[$i]}" in
      --create)
        require_ref_value "${args[$i]}" "${has_next}" "${next_val}"
        action="--create"
        create_branch="${next_val}"
        (( i += 2 ))
        ;;
      --base)
        require_ref_value "${args[$i]}" "${has_next}" "${next_val}"
        base_ref="${next_val}"
        (( i += 2 ))
        ;;
      --path)
        require_path_value "${args[$i]}" "${has_next}" "${next_val}"
        target_path="$(normalize_path "${next_val}")"
        (( i += 2 ))
        ;;
      --no-fetch)
        do_fetch="no"
        (( i += 1 ))
        ;;
      --remove)
        require_path_value "${args[$i]}" "${has_next}" "${next_val}"
        action="--remove"
        target="$(normalize_path "${next_val}")"
        (( i += 2 ))
        ;;
      --prune)
        prune="yes"
        (( i += 1 ))
        ;;
      --raw|--raw-output)
        raw="yes"
        (( i += 1 ))
        ;;
      -C|--repo)
        require_path_value "${args[$i]}" "${has_next}" "${next_val}"
        repo_dir="$(normalize_path "${next_val}")"
        (( i += 2 ))
        ;;
      -h|--help)
        print_usage
        exit 0
        ;;
      *)
        err "Unknown argument: ${args[$i]}"
        print_usage >&2
        exit 1
        ;;
    esac
  done

  # Check git is installed
  if ! command -v git >/dev/null 2>&1; then
    err "git is not installed or not in PATH."
    exit 1
  fi

  # Change to target repository if specified
  if [[ -n "${repo_dir}" ]]; then
    if [[ ! -d "${repo_dir}" ]]; then
      err "Repository directory does not exist: ${repo_dir}"
      exit 1
    fi
    CDPATH="" cd -- "${repo_dir}"
  fi

  # Ensure execution inside a git repository
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    err "Not inside a git work tree. Specify a repository path with -C <dir> or --repo <dir>."
    exit 1
  fi

  if [[ "${action}" == "--create" ]]; then
    local base_fetched="no"
    if [[ -z "${base_ref}" ]]; then
      local head_ref=""
      local has_origin="no"
      if git remote | grep -q "^origin$"; then
        has_origin="yes"
      fi
      head_ref="$(git symbolic-ref --short refs/remotes/origin/HEAD \
        2>/dev/null || true)"
      if [[ -n "${head_ref}" ]]; then
        local head_branch="${head_ref#origin/}"
        if [[ "${do_fetch}" == "yes" && "${has_origin}" == "yes" ]]; then
          git fetch origin "${head_branch}" 2>/dev/null || true
        fi
        if git rev-parse --verify -q \
          "refs/remotes/${head_ref}^{commit}" >/dev/null; then
          base_ref="${head_ref}"
          if [[ "${do_fetch}" == "yes" && "${has_origin}" == "yes" ]]; then
            base_fetched="yes"
          fi
        elif [[ "${do_fetch}" == "no" || "${has_origin}" == "no" ]] \
          && git rev-parse --verify -q \
            "refs/heads/${head_branch}^{commit}" >/dev/null; then
          base_ref="${head_branch}"
        fi
      fi
      if [[ -z "${base_ref}" ]]; then
        for candidate in origin/main origin/master main master; do
          if git rev-parse --verify -q "$candidate" >/dev/null; then
            base_ref="$candidate"
            break
          fi
        done
      fi
      if [[ -z "${base_ref}" ]]; then
        err "Could not determine base ref; pass --base <ref>."
        exit 1
      fi
    fi
    create_worktree "${create_branch}" "${base_ref}" \
      "${target_path}" "${do_fetch}" "${base_fetched}"
  fi

  if [[ "${raw}" == "yes" ]]; then
    if [[ "${prune}" == "yes" ]]; then
      git worktree prune >/dev/null 2>&1 || true
    fi
    git worktree list --porcelain
    exit 0
  fi

  # ── Remove a worktree (explicit) ────────────────────────────────────
  if [[ "${action}" == "--remove" && -n "${target}" ]]; then
    if [[ -L "${target}" ]]; then
      err "Refusing to remove symlink path: ${target}"
      exit 1
    fi
    echo "## Remove worktree: ${target}"
    echo ""
    local rm_exit=0
    git worktree remove -- "${target}" 2>&1 | sed 's/^/  /' || rm_exit=$?
    if [[ "${prune}" == "yes" ]]; then
      git worktree prune 2>&1 | sed 's/^/  /' || true
    fi
    exit "${rm_exit}"
  fi

  echo "# Worktrees"
  echo ""

  # ── 1. List worktrees ────────────────────────────────────────────────
  echo "## Active Worktrees"
  echo ""
  if git worktree list >/dev/null 2>&1; then
    git worktree list
  else
    echo "  None."
  fi
  echo ""

  # ── 2. Stale worktrees ───────────────────────────────────────────────
  echo "## Stale Worktrees (branch pruned/gone)"
  echo ""
  local stale
  stale="$(get_stale_worktrees)"
  if [[ -n "${stale}" ]]; then
    while IFS= read -r path; do
      echo "  - ${path}"
    done <<< "${stale}"
  else
    echo "  None detected."
  fi
  echo ""

  # ── 3. Prune stale administrative data ───────────────────────────────
  echo "## Prune stale administrative data"
  echo ""
  if [[ "${prune}" == "yes" ]]; then
    git worktree prune 2>&1 | sed 's/^/  /' || true
  else
    echo "  (dry-run — pass --prune to run git worktree prune)"
  fi
  echo ""
}

main "$@"
