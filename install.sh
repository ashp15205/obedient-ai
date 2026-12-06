#!/usr/bin/env bash
set -euo pipefail

# Install obedient-ai skill (and optional Claude Code PreToolUse hook)
# Usage:
#   ./install.sh [--global | --target <repo_dir>] [--with-hook]

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC_DIR="${SCRIPT_DIR}/obedient-ai"

MODE="target"
TARGET_DIR="."
WITH_HOOK="false"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --global)
      MODE="global"
      shift
      ;;
    --target)
      MODE="target"
      TARGET_DIR="${2:?missing path after --target}"
      shift 2
      ;;
    --with-hook)
      WITH_HOOK="true"
      shift
      ;;
    -h|--help)
      echo "Usage: ./install.sh [--global | --target <repo_dir>] [--with-hook]"
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      exit 2
      ;;
  esac
done

if [[ ! -d "$SRC_DIR" ]]; then
  echo "Source skill directory not found: $SRC_DIR" >&2
  exit 1
fi

if [[ "$MODE" == "global" ]]; then
  DEST_SKILL="${HOME}/.claude/skills/obedient-ai"
else
  ABS_TARGET="$(cd "$TARGET_DIR" && pwd)"
  DEST_SKILL="${ABS_TARGET}/.agents/skills/obedient-ai"
fi

mkdir -p "$(dirname "$DEST_SKILL")"
rm -rf "$DEST_SKILL"
cp -R "$SRC_DIR" "$DEST_SKILL"
rm -rf "${DEST_SKILL}/tests/__pycache__" "${DEST_SKILL}/scripts/__pycache__"
echo "Installed skill -> $DEST_SKILL"

if [[ "$WITH_HOOK" == "true" ]]; then
  if [[ "$MODE" == "global" ]]; then
    SETTINGS_FILE="${HOME}/.claude/settings.json"
    HOOK_CMD="python3 \"${DEST_SKILL}/scripts/scope-guard.py\""
  else
    SETTINGS_FILE="${ABS_TARGET}/.claude/settings.json"
    HOOK_CMD="python3 .agents/skills/obedient-ai/scripts/scope-guard.py"
  fi

  mkdir -p "$(dirname "$SETTINGS_FILE")"
  python3 - "$SETTINGS_FILE" "$HOOK_CMD" <<'PY'
import json
import sys
from pathlib import Path

settings_path = Path(sys.argv[1])
hook_cmd = sys.argv[2]

data = {}
if settings_path.exists():
    raw = settings_path.read_text(encoding="utf-8").strip()
    if raw:
        data = json.loads(raw)

hooks = data.setdefault("hooks", {})
pre_tool = hooks.setdefault("PreToolUse", [])

entry = {
    "matcher": "Read|Write|Edit|MultiEdit|Bash",
    "hooks": [{"type": "command", "command": hook_cmd}],
}

if not any(
    isinstance(item, dict)
    and any(h.get("command") == hook_cmd for h in item.get("hooks", []) if isinstance(h, dict))
    for item in pre_tool
):
    pre_tool.append(entry)

settings_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
print(f"Configured PreToolUse hook -> {settings_path}")
PY

  if [[ "$MODE" == "target" && -d "${ABS_TARGET}/.git" ]]; then
    GIT_PRE_COMMIT="${ABS_TARGET}/.git/hooks/pre-commit"
    PRE_COMMIT_MARKER="# obedient-ai pre-commit-guard"
    if [[ ! -e "$GIT_PRE_COMMIT" ]] || grep -q "$PRE_COMMIT_MARKER" "$GIT_PRE_COMMIT"; then
      cat > "$GIT_PRE_COMMIT" <<'HOOK'
#!/usr/bin/env bash
# obedient-ai pre-commit-guard
exec python3 .agents/skills/obedient-ai/scripts/pre-commit-guard.py
HOOK
      chmod +x "$GIT_PRE_COMMIT"
      echo "Configured git pre-commit hook -> $GIT_PRE_COMMIT"
    else
      echo "Notice: existing custom pre-commit hook left untouched at $GIT_PRE_COMMIT"
    fi
  fi
fi
