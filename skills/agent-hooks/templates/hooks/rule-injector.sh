#!/usr/bin/env bash
# rule-injector.sh: Dynamically inspect modified files and inject path-scoped rules
set -euo pipefail

CHANGED_FILES=$(
  {
    git diff --name-only HEAD 2>/dev/null || git diff --name-only 2>/dev/null || true
    git diff --name-only --cached 2>/dev/null || true
    git ls-files --others --exclude-standard 2>/dev/null || true
  } | awk 'NF' | sort -u
)
if [ -z "$CHANGED_FILES" ]; then
  CHANGED_FILES=$(git log -n 1 --name-only --pretty=format: 2>/dev/null || true)
fi

INJECTED_RULES=""
RULE_DIRS=(".github/instructions" ".agents/rules" ".claude/rules")

for DIR in "${RULE_DIRS[@]}"; do
  [ -d "$DIR" ] || continue
  for RULE_FILE in "$DIR"/*; do
    [ -f "$RULE_FILE" ] || continue

    # Extract applyTo, globs, or paths from YAML frontmatter (supports quoted strings, inline arrays, and multiline lists)
    GLOBS=$(
      awk '
        /^---$/ { c++; in_list=0; next }
        c==1 {
          if ($0 ~ /^(applyTo|globs|paths):[[:space:]]*/) {
            val=$0
            sub(/^[^:]*:[[:space:]]*/, "", val)
            if (val == "") { in_list=1; next }
            in_list=0
            print val
            next
          }
          if (in_list) {
            if ($0 ~ /^[[:space:]]*-[[:space:]]+/) {
              val=$0
              sub(/^[[:space:]]*-[[:space:]]+/, "", val)
              print val
              next
            }
            if ($0 !~ /^[[:space:]]*$/) {
              in_list=0
            }
          }
        }
      ' "$RULE_FILE" 2>/dev/null | tr -d "\"'[]" | tr ',' ' ' || true
    )

    if [ -n "$GLOBS" ]; then
      MATCHED=0
      for GLOB in $GLOBS; do
        GLOB_ZERO_DIR="${GLOB//\*\*\//}"
        while IFS= read -r FILE; do
          [ -n "$FILE" ] || continue
          # shellcheck disable=SC2053
          if [[ "$FILE" == $GLOB || "$FILE" == $GLOB_ZERO_DIR ]]; then
            MATCHED=1
            break 2
          fi
        done <<< "$CHANGED_FILES"
      done
      if [ "$MATCHED" -eq 1 ]; then
        CONTENT=$(awk '/^---$/{c++;next} c>=2' "$RULE_FILE")
        printf -v INJECTED_RULES '%s\n\n[RULE: %s]\n%s' "$INJECTED_RULES" "$(basename "$RULE_FILE")" "$CONTENT"
      fi
    fi
  done
done

if [ -n "$INJECTED_RULES" ]; then
  if command -v jq >/dev/null 2>&1; then
    jq -n --arg ctx "$INJECTED_RULES" '{
      hookSpecificOutput: {
        additionalContext: ("Active Path Rules:\n" + $ctx)
      }
    }'
  else
    ESCAPED_CTX=$(
      printf 'Active Path Rules:\n%s' "$INJECTED_RULES" | awk '
        BEGIN { ORS="" }
        {
          gsub(/\\/, "\\\\")
          gsub(/"/, "\\\"")
          gsub(/\t/, "\\t")
          gsub(/\r/, "\\r")
          if (NR > 1) printf "\\n"
          printf "%s", $0
        }
      '
    )
    printf '{"hookSpecificOutput":{"additionalContext":"%s"}}\n' "$ESCAPED_CTX"
  fi
else
  echo '{}'
fi
