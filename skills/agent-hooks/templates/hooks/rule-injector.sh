#!/usr/bin/env bash
# rule-injector.sh: Inject path-scoped rules matching modified repository files
set -euo pipefail

SRC="${BASH_SOURCE[0]}"
while [[ -L "${SRC}" ]]; do
  SRC_DIR="$(cd -P "$(dirname "${SRC}")" && pwd)"
  LINK_TARGET="$(readlink "${SRC}")"
  if [[ "${LINK_TARGET}" == /* ]]; then
    SRC="${LINK_TARGET}"
  else
    SRC="${SRC_DIR}/${LINK_TARGET}"
  fi
done
SCRIPT_DIR="$(cd -P "$(dirname "${SRC}")" && pwd)"

if ! command -v python3 >/dev/null 2>&1; then
  echo '{}'
  exit 0
fi

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
if [[ -n "${REPO_ROOT}" ]]; then
  cd "${REPO_ROOT}"
fi

collect_changed() {
  git diff -z --name-only HEAD 2>/dev/null \
    || git diff -z --name-only 2>/dev/null || true
  git diff -z --name-only --cached 2>/dev/null || true
  git ls-files -z --others --exclude-standard 2>/dev/null || true
}

changed_bytes="$(collect_changed | wc -c | tr -d ' ')"
if [[ "${changed_bytes}" -gt 0 ]]; then
  collect_changed | python3 "${SCRIPT_DIR}/rule_injector.py" --nul
else
  { git log -n 1 -z --name-only --pretty=format: 2>/dev/null || true; } \
    | python3 "${SCRIPT_DIR}/rule_injector.py" --nul
fi
