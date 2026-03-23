#!/usr/bin/env python3
"""Runner that reproduces the original billing lookup failure.

Simulates the same behavior: calls lookup_billing 5 times,
gets timeout errors each time, and terminates with an error.
"""

import json
import os
import sys


def main() -> None:
    output_path = os.environ.get("REPLAYKIT_OUTPUT_PATH")
    if not output_path:
        print("ERROR: REPLAYKIT_OUTPUT_PATH not set", file=sys.stderr)
        sys.exit(1)

    # Reproduce the failure: repeated tool calls, no answer, error
    result = {
        "run_id": "reproduce-001",
        "status": "error",
        "final_output": "",
        "tool_calls": [
            {
                "tool_name": "lookup_billing",
                "tool_args": {"user_id": "usr_8821", "date": "2024-03-03"},
                "tool_output": "Error: billing service timeout",
            }
            for _ in range(5)
        ],
        "errors": ["Max tool call limit exceeded. Agent terminated."],
        "metadata": {"runner": "reproduce_failure"},
    }

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    print("Reproduced original failure: 5 failed lookup_billing calls, error termination.")


if __name__ == "__main__":
    main()
