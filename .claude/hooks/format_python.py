"""PostToolUse hook for Edit/Write: run ruff on the edited Python file and report problems.

Never blocks. Prints ruff's remaining findings so Claude can fix them.
"""

import json
import shutil
import subprocess
import sys


def main() -> int:
    try:
        path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
    except (json.JSONDecodeError, AttributeError):
        return 0
    if not path.endswith(".py") or not shutil.which("ruff"):
        return 0
    subprocess.run(["ruff", "check", "--fix", "--quiet", path], check=False)  # noqa: S603, S607
    left = subprocess.run(["ruff", "check", "--quiet", path], capture_output=True, text=True,  # noqa: S603, S607
                          check=False)
    if left.stdout.strip():
        print(left.stdout, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
