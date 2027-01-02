#!/usr/bin/env bash
# rule-injector.sh: Dynamically inspect modified files and inject path-scoped rules
set -euo pipefail

CHANGED_FILES=$(
  {
    git -c core.quotePath=false diff --name-only HEAD 2>/dev/null \
      || git -c core.quotePath=false diff --name-only 2>/dev/null || true
    git -c core.quotePath=false diff --name-only --cached 2>/dev/null || true
    git -c core.quotePath=false ls-files --others --exclude-standard 2>/dev/null || true
  } | awk 'NF' | sort -u
)
if [ -z "$CHANGED_FILES" ]; then
  CHANGED_FILES=$(
    git -c core.quotePath=false log -n 1 --name-only --pretty=format: 2>/dev/null || true
  )
fi

INJECTED_RULES=""
RULE_DIRS=(".github/instructions" ".agents/rules" ".claude/rules")

match_rule_file() {
  local rule_file="$1"
  CHANGED_FILES="$CHANGED_FILES" awk '
    function trim(s) {
      sub(/^[[:space:]]+/, "", s)
      sub(/[[:space:]]+$/, "", s)
      return s
    }

    function strip_inline_comment(s,    i, len, ch, q, out) {
      len = length(s)
      q = ""
      out = ""
      for (i = 1; i <= len; i++) {
        ch = substr(s, i, 1)
        if (q != "") {
          if (ch == q && substr(s, i - 1, 1) != "\\") q = ""
          out = out ch
        } else if (ch == "\"" || ch == "\x27") {
          q = ch
          out = out ch
        } else if (ch == "#" && (i == 1 || substr(s, i - 1, 1) ~ /[[:space:]]/)) {
          break
        } else {
          out = out ch
        }
      }
      return trim(out)
    }

    function unquote_item(s,    len, first, last) {
      s = trim(s)
      len = length(s)
      if (len >= 2) {
        first = substr(s, 1, 1)
        last = substr(s, len, 1)
        if ((first == "\"" && last == "\"") || (first == "\x27" && last == "\x27")) {
          s = substr(s, 2, len - 2)
        }
      }
      return s
    }

    function emit_flow_items(raw,    i, len, ch, q, brace, bracket, cur, tok) {
      len = length(raw)
      q = ""
      brace = 0
      bracket = 0
      cur = ""
      for (i = 1; i <= len; i++) {
        ch = substr(raw, i, 1)
        if (q != "") {
          if (ch == q && substr(raw, i - 1, 1) != "\\") q = ""
          cur = cur ch
        } else if (ch == "\"" || ch == "\x27") {
          q = ch
          cur = cur ch
        } else if (ch == "{") {
          brace++
          cur = cur ch
        } else if (ch == "}" && brace > 0) {
          brace--
          cur = cur ch
        } else if (ch == "[") {
          bracket++
          cur = cur ch
        } else if (ch == "]" && bracket > 0) {
          bracket--
          cur = cur ch
        } else if (ch == "," && brace == 0 && bracket == 0) {
          tok = unquote_item(cur)
          if (tok != "") globs[++nglobs] = tok
          cur = ""
        } else {
          cur = cur ch
        }
      }
      tok = unquote_item(cur)
      if (tok != "") globs[++nglobs] = tok
    }

    function add_value_token(raw,    len, inner) {
      raw = strip_inline_comment(raw)
      if (raw == "") return
      len = length(raw)
      if (substr(raw, 1, 1) == "[" && substr(raw, len, 1) == "]") {
        inner = substr(raw, 2, len - 2)
        emit_flow_items(inner)
      } else if (substr(raw, 1, 1) == "\"" || substr(raw, 1, 1) == "\x27") {
        emit_flow_items(raw)
      } else {
        emit_flow_items(raw)
      }
    }

    function glob_to_ere(g,    i, len, ch, nxt, out, in_class, in_brace) {
      len = length(g)
      out = "^"
      in_class = 0
      in_brace = 0
      for (i = 1; i <= len; i++) {
        ch = substr(g, i, 1)
        if (in_class) {
          if (ch == "]") {
            in_class = 0
            out = out "]"
          } else {
            out = out ch
          }
          continue
        }
        if (ch == "[") {
          in_class = 1
          if (i < len && substr(g, i + 1, 1) == "!") {
            out = out "[^"
            i++
          } else {
            out = out "["
          }
        } else if (ch == "{") {
          in_brace++
          out = out "("
        } else if (ch == "}" && in_brace > 0) {
          in_brace--
          out = out ")"
        } else if (ch == "," && in_brace > 0) {
          out = out "|"
        } else if (ch == "*") {
          nxt = (i < len) ? substr(g, i + 1, 1) : ""
          if (nxt == "*") {
            if (i + 2 <= len && substr(g, i + 2, 1) == "/") {
              out = out "(.*/)?"
              i += 2
            } else {
              out = out ".*"
              i += 1
            }
          } else {
            out = out "[^/]*"
          }
        } else if (ch == "?") {
          out = out "[^/]"
        } else if (ch ~ /[.()+|^$\\]/) {
          out = out "\\" ch
        } else {
          out = out ch
        }
      }
      return out "$"
    }

    BEGIN {
      nfiles = split(ENVIRON["CHANGED_FILES"], files, "\n")
      c = 0
      in_list = 0
      in_flow = 0
      flow_buf = ""
      nglobs = 0
    }
    {
      sub(/\r$/, "")
      if ($0 == "---") {
        c++
        in_list = 0
        in_flow = 0
        next
      }
      if (c != 1) next

      if (in_flow) {
        line = strip_inline_comment($0)
        flow_buf = (flow_buf == "") ? line : flow_buf ", " line
        if (line ~ /\]$/) {
          in_flow = 0
          sub(/^\[/, "", flow_buf)
          sub(/\]$/, "", flow_buf)
          emit_flow_items(flow_buf)
          flow_buf = ""
        }
        next
      }

      if ($0 ~ /^(applyTo|globs|paths):[[:space:]]*/) {
        val = $0
        sub(/^[^:]*:[[:space:]]*/, "", val)
        val = strip_inline_comment(val)
        in_list = 0
        if (val == "") {
          in_list = 1
          next
        }
        if (substr(val, 1, 1) == "[" && val !~ /\]$/) {
          in_flow = 1
          flow_buf = val
          next
        }
        add_value_token(val)
        next
      }

      if (in_list) {
        if ($0 ~ /^[[:space:]]*$/ || $0 ~ /^[[:space:]]*#/) next
        if ($0 ~ /^[[:space:]]*-[[:space:]]+/) {
          val = $0
          sub(/^[[:space:]]*-[[:space:]]+/, "", val)
          val = strip_inline_comment(val)
          if (val != "") globs[++nglobs] = unquote_item(val)
          next
        }
        in_list = 0
      }
    }
    END {
      for (g = 1; g <= nglobs; g++) {
        re = glob_to_ere(globs[g])
        for (f = 1; f <= nfiles; f++) {
          if (files[f] != "" && files[f] ~ re) {
            exit 0
          }
        }
      }
      exit 1
    }
  ' "$rule_file"
}

for DIR in "${RULE_DIRS[@]}"; do
  [ -d "$DIR" ] || continue
  for RULE_FILE in "$DIR"/*; do
    [ -f "$RULE_FILE" ] || continue
    if match_rule_file "$RULE_FILE"; then
      CONTENT=$(awk '{ sub(/\r$/, "") } /^---$/{c++;next} c>=2' "$RULE_FILE")
      if [ -z "$INJECTED_RULES" ]; then
        printf -v INJECTED_RULES '[RULE: %s]\n%s' "$(basename "$RULE_FILE")" "$CONTENT"
      else
        printf -v INJECTED_RULES '%s\n\n[RULE: %s]\n%s' \
          "$INJECTED_RULES" "$(basename "$RULE_FILE")" "$CONTENT"
      fi
    fi
  done
done

if [ -n "$INJECTED_RULES" ]; then
  if command -v jq >/dev/null 2>&1; then
    jq -n --arg ctx "$INJECTED_RULES" '{
      hookSpecificOutput: {
        additionalContext: ("Active Path Rules:\n\n" + $ctx)
      }
    }'
  else
    ESCAPED_CTX=$(
      printf 'Active Path Rules:\n\n%s' "$INJECTED_RULES" | awk '
        BEGIN {
          ORS = ""
          for (i = 1; i < 32; i++) {
            c = sprintf("%c", i)
            if (i == 8) esc[c] = "\\b"
            else if (i == 9) esc[c] = "\\t"
            else if (i == 10) esc[c] = "\\n"
            else if (i == 12) esc[c] = "\\f"
            else if (i == 13) esc[c] = "\\r"
            else esc[c] = sprintf("\\u%04x", i)
          }
        }
        {
          if (NR > 1) printf "\\n"
          len = length($0)
          for (j = 1; j <= len; j++) {
            ch = substr($0, j, 1)
            if (ch == "\\") printf "\\\\"
            else if (ch == "\"") printf "\\\""
            else if (ch in esc) printf "%s", esc[ch]
            else printf "%s", ch
          }
        }
      '
    )
    printf '{"hookSpecificOutput":{"additionalContext":"%s"}}\n' "$ESCAPED_CTX"
  fi
else
  echo '{}'
fi
