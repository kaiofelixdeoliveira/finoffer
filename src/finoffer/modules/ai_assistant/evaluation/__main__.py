"""``python -m finoffer.modules.ai_assistant.evaluation [--json] [--seal]``.

Runs the golden set offline against the deterministic mock (no network). ``--seal NEW_VERSION``
rewrites version and checksum after an intentional golden set change.
"""

import argparse
import asyncio
import json
import sys

from finoffer.modules.ai_assistant.evaluation.harness import run_evaluation
from finoffer.modules.ai_assistant.evaluation.models import load_golden_set, seal_golden_set
from finoffer.modules.ai_assistant.providers.mock import MockLLMProvider


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evaluation")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument(
        "--seal", metavar="NEW_VERSION", help="re-seal after a change, bumping version"
    )
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="use the default echo mock instead of the reference responder",
    )
    args = parser.parse_args(argv)
    if args.seal:
        print(seal_golden_set(args.seal))
        return 0
    golden = load_golden_set()
    if args.baseline:
        provider = MockLLMProvider()
    else:
        from finoffer.modules.ai_assistant.evaluation.reference import reference_responder

        provider = MockLLMProvider(reference_responder(golden))
    report = asyncio.run(run_evaluation(provider, golden))
    print(
        json.dumps(report.to_dict(), indent=2, ensure_ascii=False) if args.json else report.render()
    )
    return 0 if report.tool_gate_passed else 1


if __name__ == "__main__":
    sys.exit(main())
