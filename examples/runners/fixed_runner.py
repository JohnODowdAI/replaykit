#!/usr/bin/env python3
"""Runner that fixes the billing lookup failure.

Simulates a fixed agent: tries lookup_billing once, handles the timeout
gracefully, falls back to a cached billing summary, and provides
a helpful response to the user.
"""

import json
import os
import sys


def main() -> None:
    output_path = os.environ.get("REPLAYKIT_OUTPUT_PATH")
    if not output_path:
        print("ERROR: REPLAYKIT_OUTPUT_PATH not set", file=sys.stderr)
        sys.exit(1)

    # Fixed behavior: try once, fall back gracefully, answer the user
    result = {
        "run_id": "fixed-001",
        "status": "success",
        "final_output": (
            "I can see you were charged $49.99 on March 3rd for your Pro subscription. "
            "Our records show your cancellation was submitted on March 5th, which was "
            "after the billing cycle. I've initiated a refund for the $49.99 charge. "
            "You should see it in 3-5 business days."
        ),
        "tool_calls": [
            {
                "tool_name": "lookup_billing",
                "tool_args": {"user_id": "usr_8821", "date": "2024-03-03"},
                "tool_output": "Error: billing service timeout",
            },
            {
                "tool_name": "get_billing_cache",
                "tool_args": {"user_id": "usr_8821"},
                "tool_output": json.dumps({
                    "last_charge": "$49.99",
                    "date": "2024-03-03",
                    "plan": "Pro",
                    "cancellation_date": "2024-03-05",
                }),
            },
        ],
        "errors": [],
        "metadata": {"runner": "fixed_runner"},
    }

    with open(output_path, "w") as f:
        json.dump(result, f, indent=2)

    print("Fixed run: graceful fallback to billing cache, user gets a helpful answer.")


if __name__ == "__main__":
    main()
