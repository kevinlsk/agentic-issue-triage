from __future__ import annotations

import sys

from issue_triage.eval import eval_main
from issue_triage.eval_gate import eval_gate_main
from issue_triage.worker import main


def cli(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args == ["worker"]:
        main()
        return
    if args[:1] == ["eval"]:
        raise SystemExit(eval_main(args[1:]))
    if args[:1] == ["eval-gate"]:
        raise SystemExit(eval_gate_main(args[1:]))
    raise SystemExit("usage: python -m issue_triage worker|eval|eval-gate")


if __name__ == "__main__":
    cli()
