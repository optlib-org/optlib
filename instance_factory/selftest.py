"""Quick harness self-test for compute jobs.

The job script runs the full test suite the first time a code and environment fingerprint is seen
on a compute node and records a stamp (see ``workflow.harness_fingerprint``). Later jobs with the
same fingerprint run only this check: the harness modules import, and SCIP writes, reloads and
solves a small model whose snapshot the independent MPS reader reproduces.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path


def main() -> None:
    from pyscipopt import Model

    from . import features, generic_validation, generic_worker, mps, solvers  # noqa: F401 (import check)

    model = Model()
    model.hideOutput()
    x = model.addVar("x", vtype="I", lb=0, ub=10)
    y = model.addVar("y", vtype="C", lb=0, ub=5)
    model.addCons(x + y >= 3.5, name="cover")
    model.addCons(2 * x + y <= 12, name="cap")
    model.setObjective(3 * x + 2 * y, "minimize")
    expected = generic_validation.extract_model(model)
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "selftest.mps"
        model.writeProblem(str(path), trans=False)
        model.freeProb()
        if not generic_validation.compare_models(expected, mps.read_mps(path))["valid"]:
            raise SystemExit("selftest: MPS roundtrip differs")
        result = solvers.solve("scip", path, 30, with_values=True)
    checked = generic_validation.check_solution(expected, result["values"], result["objective"])
    if result["status"] != "optimal" or abs(result["objective"] - 7.0) > 1e-6 or not checked["valid"]:
        raise SystemExit(f"selftest: unexpected solve result {result['status']} {result['objective']}")
    print("harness selftest passed")


if __name__ == "__main__":
    main()
    sys.exit(0)
