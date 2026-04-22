#!/usr/bin/env python3
"""
Generate and write the OpenAPI spec to docs/openapi.json.

Usage:
    python scripts/generate_openapi.py              # write to docs/openapi.json
    python scripts/generate_openapi.py --check      # check if spec is up-to-date

The --check flag is used in CI to ensure the committed spec matches what
FastAPI generates.  If they diverge, the CI step fails and the developer
is prompted to regenerate.
"""

import argparse
import json
import os
import sys

# Ensure project root is on the path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Bootstrap test stubs (same approach as tests/conftest.py) so the app
# imports without live external services.
import tests.conftest  # noqa: F401 — side-effect: stubs sys.modules
from api.main import app

OUTPUT_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "docs",
    "openapi.json",
)


def generate() -> dict:
    return app.openapi()


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenAPI spec generator")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check that the committed spec matches the generated spec",
    )
    args = parser.parse_args()

    spec = generate()
    spec_json = json.dumps(spec, indent=2, sort_keys=True)

    if args.check:
        try:
            with open(OUTPUT_PATH) as f:
                committed = json.dumps(json.load(f), indent=2, sort_keys=True)
        except FileNotFoundError:
            print(f"ERROR: {OUTPUT_PATH} does not exist. Run without --check to generate it.")
            sys.exit(1)

        if spec_json != committed:
            import difflib

            diff = difflib.unified_diff(
                committed.splitlines(),
                spec_json.splitlines(),
                fromfile="committed docs/openapi.json",
                tofile="generated (live)",
                lineterm="",
                n=3,
            )
            print(
                "ERROR: The committed OpenAPI spec is out of date.\n"
                "Run 'python scripts/generate_openapi.py' and commit the result.\n"
                "--- first 200 lines of diff follow ---"
            )
            for i, line in enumerate(diff):
                if i >= 200:
                    print("... (diff truncated)")
                    break
                print(line)
            sys.exit(1)
        print(f"OK: OpenAPI spec is up-to-date ({len(spec['paths'])} paths).")
    else:
        os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
        with open(OUTPUT_PATH, "w") as f:
            json.dump(spec, f, indent=2, sort_keys=True)
        print(f"Written: {OUTPUT_PATH} ({len(spec['paths'])} paths)")


if __name__ == "__main__":
    main()
