#!/usr/bin/env bash
# rule-injector.sh: Inject path-scoped rules matching modified repository files
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

CHANGED_FILES=$(
  {
    git -c core.quotePath=false diff --name-only HEAD 2>/dev/null \
      || git -c core.quotePath=false diff --name-only 2>/dev/null || true
    git -c core.quotePath=false diff --name-only --cached 2>/dev/null || true
    git -c core.quotePath=false ls-files --others --exclude-standard \
      2>/dev/null || true
  } | awk 'NF' | sort -u
)
if [[ -z "${CHANGED_FILES}" ]]; then
  CHANGED_FILES=$(
    git -c core.quotePath=false log -n 1 --name-only --pretty=format: \
      2>/dev/null || true
  )
fi

printf '%s\n' "${CHANGED_FILES}" | python3 "${SCRIPT_DIR}/rule_injector.py"
