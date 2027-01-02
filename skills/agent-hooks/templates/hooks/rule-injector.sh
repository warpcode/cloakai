#!/usr/bin/env bash
# rule-injector.sh: Inject path-scoped rules matching modified repository files
set -euo pipefail
unset CDPATH

src="${BASH_SOURCE[0]}"
while [[ -L "${src}" ]]; do
  src_dir="$(cd -P "$(dirname "${src}")" && pwd)"
  link_target="$(readlink "${src}")"
  if [[ "${link_target}" == /* ]]; then
    src="${link_target}"
  else
    src="${src_dir}/${link_target}"
  fi
done
SCRIPT_DIR="$(cd -P "$(dirname "${src}")" && pwd)"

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

tmp_file="$(mktemp)"
trap 'rm -f "${tmp_file}"' EXIT
collect_changed >"${tmp_file}"

if [[ -s "${tmp_file}" ]]; then
  python3 "${SCRIPT_DIR}/rule_injector.py" --nul <"${tmp_file}"
else
  { git log -n 1 -z --name-only --pretty=format: 2>/dev/null || true; } \
    | python3 "${SCRIPT_DIR}/rule_injector.py" --nul
fi
