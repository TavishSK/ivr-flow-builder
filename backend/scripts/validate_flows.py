from __future__ import annotations

import json
import sys
from pathlib import Path

from app.core.flow_validator import validate_flow

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FLOWS_DIRECTORY = PROJECT_ROOT / "flows"


def main() -> int:
    files = sorted(FLOWS_DIRECTORY.glob("*.json"))

    if not files:
        print("No JSON flow files found.")
        return 1

    failed = False

    for path in files:
        try:
            flow = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as error:
            print(f"FAIL: {path.name}: {error}")
            failed = True
            continue

        issues = validate_flow(flow)

        if issues:
            failed = True
            print(f"\nFAIL: {path.name}")

            for issue in issues:
                node = issue.node_id or "flow"
                print(f"  [{issue.code}] {node}: {issue.message}")
        else:
            print(f"PASS: {path.name}")

    if failed:
        print("\nOne or more flows failed validation.")
        return 1

    print(f"\nAll {len(files)} example flows are valid.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
