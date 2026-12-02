"""PreToolUse hook for Bash: block commands that break ForgeGuard's lab-safety rules.

Python, not shell, so it runs the same on Windows, macOS and Linux.
Exit 2 blocks the command and shows the reason to Claude. Exit 0 allows it.
"""

import ipaddress
import json
import re
import sys

ICS_PORTS = {"502", "4840", "20000", "44818", "102", "1883", "47808"}
RULES = [
    (r"\b(nmap|masscan|zmap|shodan|plcscan|s7scan)\b",
     "network scanners are not allowed; ForgeGuard never scans (lab-safety rule 1)"),
    (r"git\s+add\b.*(data/raw|data/index|manuals/|\.env\b|\.pdf\b)",
     "raw data, manuals, the knowledge index and .env must not be committed"),
    (r"git\s+push\b.*(--force|-f\b)", "force-push is blocked; ask the user"),
    (r"rm\s+-[a-z]*r[a-z]*f?\s+(/|~|\$HOME)(\s|$)", "recursive delete of / or home is blocked"),
    (r"docker\s+compose\b.*\bnetwork\b.*internal", "do not change the lab network isolation"),
]


def public_ics_target(cmd: str) -> str | None:
    """Find a public IP used together with an industrial protocol port or URL."""
    for m in re.finditer(r"(?:opc\.tcp://|modbus://|tcp://|\s|^)(\d{1,3}(?:\.\d{1,3}){3})(?::(\d+))?", cmd):
        ip, port = m.group(1), m.group(2)
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.is_private or addr.is_loopback or addr.is_unspecified:
            continue
        if "opc.tcp://" in m.group(0) or (port in ICS_PORTS) or re.search(rf"\b({'|'.join(ICS_PORTS)})\b", cmd):
            return ip
    return None


def main() -> int:
    try:
        cmd = json.load(sys.stdin).get("tool_input", {}).get("command", "")
    except (json.JSONDecodeError, AttributeError):
        return 0
    for pattern, reason in RULES:
        if re.search(pattern, cmd, re.IGNORECASE):
            print(f"Blocked by .claude/hooks/validate_bash.py: {reason}", file=sys.stderr)
            return 2
    ip = public_ics_target(cmd)
    if ip:
        print(f"Blocked: {ip} is a public address on an industrial protocol. Lab targets only "
              "(127.0.0.1, private ranges, or the compose service names).", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
