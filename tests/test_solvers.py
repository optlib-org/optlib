"""Pluggable solvers: adapters, plugins, configuration and solver comparisons."""
import argparse
import json
import os
import sys
import types

import pytest

from instance_factory import labels, solvers, workflow

requires_slurm = pytest.mark.skipif(not (os.environ.get("SLURM_JOB_ID") or os.environ.get("OPTLIB_JOB_ID")),
                                    reason="Solving runs only inside a compute job")


@pytest.fixture(autouse=True)
def clean_plugins():
    yield
    solvers._PLUGINS.clear()


def mps(tmp_path):
    pyscipopt = pytest.importorskip("pyscipopt")
    from instance_factory.generic_validation import extract_model
    model = pyscipopt.Model()
    model.hideOutput()
    x = model.addVar("x", vtype="I", lb=0, ub=10)
    y = model.addVar("y", vtype="C", lb=0, ub=5)
    model.addCons(x + y >= 3.5, name="cover")
    model.addCons(2 * x + y <= 12, name="cap")
    model.setObjective(3 * x + 2 * y, "minimize")
    snapshot = extract_model(model)
    model.writeProblem(str(tmp_path / "m.mps"), trans=False)
    model.freeProb()
    return tmp_path / "m.mps", snapshot


def test_plugin_from_file_is_registered_and_its_result_is_validated(tmp_path):
    adapter = tmp_path / "adapter.py"
    adapter.write_text("def solve(path, time_limit, *, threads=1, with_values=True, details=False):\n"
                       "    return {'solver': 'mine', 'version': '1', 'raw_status': 'OPT', 'status': 'optimal', 'sense': 'minimize',\n"
                       "            'has_solution': True, 'objective': 7.0, 'dual_bound': 7.0, 'gap': 0.0, 'seconds': 0.1,\n"
                       "            'nodes': 1, 'values': {'x': 1.0, 'y': 2.5}}\n"
                       "def broken(path, time_limit, **options):\n    return {'status': 'solved'}\n")
    solvers.load_plugins({"mine": f"{adapter}:solve", "bad": f"{adapter}:broken"})
    assert "mine" in solvers.known() and "mine" in solvers.available()
    assert solvers.solve("mine", tmp_path / "m.mps", 5)["objective"] == 7.0
    with pytest.raises(ValueError, match="invalid result"):
        solvers.solve("bad", tmp_path / "m.mps", 5)
    with pytest.raises(ValueError, match="built-in"):
        solvers.register("scip", lambda *a, **k: None)
    with pytest.raises(ValueError, match="module:function"):
        solvers.load_plugins({"x": "no-colon"})


def test_gurobi_adapter_maps_results(tmp_path, monkeypatch):
    class Var:
        def __init__(self, name, value):
            self.VarName, self.X = name, value

    class Model:
        Status, SolCount, ObjVal, ObjBound, MIPGap, Runtime, NodeCount, ModelSense = 9, 1, 8.0, 7.5, 0.0625, 3.5, 42, 1
        def __init__(self):
            self.Params = types.SimpleNamespace()
        def optimize(self):
            pass
        def getVars(self):
            return [Var("x", 2.0), Var("y", 0.0)]
        def dispose(self):
            pass

    GRB = types.SimpleNamespace(OPTIMAL=2, INFEASIBLE=3, INF_OR_UNBD=4, UNBOUNDED=5, TIME_LIMIT=9, MAXIMIZE=-1)
    fake = types.SimpleNamespace(GRB=GRB, Env=lambda params: types.SimpleNamespace(dispose=lambda: None),
                                 read=lambda path, env: Model(), gurobi=types.SimpleNamespace(version=lambda: (11, 0, 1)))
    monkeypatch.setitem(sys.modules, "gurobipy", fake)
    result = solvers.solve_gurobi(tmp_path / "m.mps", 60, threads=2)
    assert result["status"] == "time_limit" and result["version"] == "11.0.1" and result["sense"] == "minimize"
    assert result["objective"] == 8.0 and result["dual_bound"] == 7.5 and result["nodes"] == 42
    assert result["values"] == {"x": 2.0, "y": 0.0} and all(key in result for key in solvers.RESULT_KEYS)


def test_cli_flags_validate_solvers_and_load_modules_in_compute_jobs(tmp_path):
    parser = argparse.ArgumentParser()
    solvers.add_arguments(parser)
    config = {"compute": {"backend": "slurm"}, "slurm": {"account": "a", "partition": "p", "time": "00:10:00", "memory": "1G",
                        "python_module": "python/3.12.10", "cpus": 1, "environment": "/env"}}
    solvers.apply_arguments(config, parser.parse_args(["--solver", "mine", "--solver-plugin", "mine=pkg.mod:solve",
                                                       "--module", "gurobi/11.0.1"]))
    assert config["solver"] == {"name": "mine", "plugins": {"mine": "pkg.mod:solve"}}
    script = workflow.compute_script(tmp_path, config, tmp_path / "generator.py").read_text()
    assert "module load python/3.12.10 gurobi/11.0.1" in script
    for argv, message in ((["--solver", "nope"], "Unknown solver"), (["--module", "x; rm"], "Invalid module"),
                          (["--solver-plugin", "scip=a:b"], "NAME=MODULE:FUNCTION")):
        with pytest.raises(ValueError, match=message):
            solvers.apply_arguments({"slurm": {}}, parser.parse_args(argv))


def test_solver_summary_compares_solvers_on_rechecked_results():
    labels_by_seed = {
        "1": {"solvers": [{"solver": "scip", "status": "optimal", "seconds": 1.0, "gap": 0.0, "incumbent_check": {"valid": True}},
                          {"solver": "highs", "status": "time_limit", "seconds": 60, "gap": 0.1, "incumbent_check": {"valid": True}}]},
        "2": {"solvers": [{"solver": "scip", "status": "optimal", "seconds": 3.0, "gap": 0.0, "incumbent_check": {"valid": True}},
                          {"solver": "highs", "status": "error", "error": "license"}]}}
    summary = labels.solver_summary(labels_by_seed, ["scip", "highs"], 60)
    assert summary["scip"]["solved_optimal"] == 2 and summary["scip"]["shifted_geomean_seconds"] == pytest.approx(((2 * 4) ** 0.5) - 1, abs=1e-3)
    assert summary["highs"] == {"instances": 2, "errors": 1, "solved_optimal": 0, "with_checked_solution": 1,
                                "shifted_geomean_seconds": 60.0, "mean_gap": 0.1}


@requires_slurm
def test_audit_with_highs_rechecks_its_incumbent(tmp_path):
    pytest.importorskip("highspy")
    from instance_factory.generic_validation import audit_mps
    path, snapshot = mps(tmp_path)
    audit = audit_mps(path, snapshot, 10, solver="highs")
    assert audit["valid"] and audit["solver"]["name"] == "highs" and audit["solver_status"] == "optimal"
    assert audit["incumbent_validation"] == "passed" and audit["objective"] == pytest.approx(7.0, abs=1e-5)
    scip = audit_mps(path, snapshot, 10)
    assert scip["solver"]["name"] == "scip" and scip["objective"] == pytest.approx(audit["objective"])


def test_optimal_claims_agree_when_their_gap_intervals_overlap():
    scip = {"solver": "scip", "status": "optimal", "objective": 104319.0, "dual_bound": 104319.0}
    highs = {"solver": "highs", "status": "optimal", "objective": 104320.0, "dual_bound": 104310.0}  # 1e-4 default gap
    assert solvers.agreement([scip, highs])["status"] == "agree"
    wrong = {"solver": "highs", "status": "optimal", "objective": 104330.0, "dual_bound": 104325.0}
    assert solvers.agreement([scip, wrong])["status"] == "disagree"
    assert solvers.agreement([scip])["status"] == "not_comparable"


def test_optional_solvers_are_listed_and_installed_only_on_request(monkeypatch, capsys):
    monkeypatch.setattr(solvers, "_installed", lambda module: module in {"pyscipopt", "highspy"})
    monkeypatch.setattr(solvers, "brisk_binary", lambda: None)
    rows = {row["solver"]: row for row in solvers.status()}
    assert rows["scip"]["required"] and rows["highs"]["installed"] and not rows["gurobi"]["installed"]
    assert rows["gurobi"]["install"] == "python -m instance_factory solvers install gurobi" and rows["gurobi"]["license"]
    assert solvers.available() == ["scip", "highs"]
    solvers.main([])
    listing = capsys.readouterr().out
    assert "not installed" in listing and "solvers install gurobi" in listing and "--solver-plugin" in listing

    parser = argparse.ArgumentParser()
    solvers.add_arguments(parser)
    with pytest.raises(ValueError, match="solvers install gurobi.*license"):
        solvers.apply_arguments({"slurm": {}}, parser.parse_args(["--solver", "gurobi"]))

    runs = []
    monkeypatch.setattr(solvers.subprocess, "run", lambda command, check: runs.append(command) or types.SimpleNamespace(returncode=0))
    solvers.main(["install", "gurobi==11.0.1", "--dry-run"])
    assert runs == [] and "gurobipy==11.0.1" in capsys.readouterr().out
    solvers.main(["install", "highs", "gurobi==11.0.1"])
    assert runs == [[sys.executable, "-m", "pip", "install", "--only-binary=:all:", "highspy==1.11.0", "gurobipy==11.0.1"]]
    assert "Gurobi needs a license" in capsys.readouterr().out
    for argv in (["install", "scip"], ["install", "cplex"], ["install", "gurobi==1; rm -rf"]):
        with pytest.raises(SystemExit):
            solvers.main(argv)
    assert len(runs) == 1


def test_solvers_is_a_cli_subcommand(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["instance_factory", "solvers", "list", "--json"])
    workflow.main()
    assert {row["solver"] for row in json.loads(capsys.readouterr().out)} == {"scip", "highs", "gurobi", "copt", "brisk"}


def test_job_script_starts_a_solver_broker_outside_the_sandbox_for_network_licensed_solvers(tmp_path):
    from instance_factory import compute
    config = {"instance": "custom", "compute": {"backend": "local", "max_cpus": 1, "slots_dir": str(tmp_path / "slots")}}
    compute.set_resources(config, cpus=1, memory="1G", time="00:05:00")
    assert "solvers serve" not in compute.job_script(tmp_path, config, tmp_path / "generator.py").read_text()
    config["solver"] = {"name": "gurobi"}
    script = compute.job_script(tmp_path, config, tmp_path / "generator.py").read_text()
    assert script.index("solvers serve") < script.index("unshare --user")
    assert "export OPTLIB_SOLVER_SOCKET" in script and 'kill "$solver_broker"' in script
    assert solvers.needs_broker({"labels": {"solvers": ["scip", "gurobi"]}})
    assert not solvers.needs_broker({**config, "sandbox": "none"})
    # An SDP's files go to BRISK, which needs no license and no broker; a run that names COPT for them has a broker
    # that serves COPT alone, so an installed solver whose license expired keeps no SDP job from starting.
    sdp = {**config, "solver": {"name": "scip"}, "collection": "sdp"}
    assert solvers.brokered(sdp) == []
    sdp["solver"] = {"name": "copt"}
    assert solvers.brokered(sdp) == ["copt"]
    assert 'solvers serve --socket "$solver_socket" --solver copt &' in compute.job_script(
        tmp_path, sdp, tmp_path / "generator.py").read_text()


@requires_slurm
def test_broker_solves_for_sandboxed_code_and_removes_its_socket(tmp_path, monkeypatch):
    import multiprocessing
    import tempfile
    import time
    path, _ = mps(tmp_path)
    monkeypatch.setattr(solvers, "NETWORK_LICENSED", {"scip"})
    socket_path = os.path.join(tempfile.mkdtemp(prefix="broker", dir="/tmp"), "s.sock")
    broker = multiprocessing.get_context("fork").Process(target=solvers.serve, args=(socket_path,))
    broker.start()
    try:
        for _ in range(200):
            if os.path.exists(socket_path):
                break
            time.sleep(0.05)
        monkeypatch.setenv(solvers.BROKER_SOCKET, socket_path)
        result = solvers.solve("scip", path, 10, with_values=True)
        assert result["status"] == "optimal" and result["objective"] == pytest.approx(7.0)
        assert result["values"]["y"] == pytest.approx(3.5)
        with pytest.raises(RuntimeError, match="only runs scip"):
            solvers._brokered(socket_path, "highs", path, 10, {})
    finally:
        broker.terminate()
    # A broker serves the solvers it is given, and checks no other license.
    monkeypatch.setattr(solvers, "LICENSE_CHECKS", {"gurobi": lambda: (_ for _ in ()).throw(RuntimeError("expired"))})
    monkeypatch.setattr(solvers, "NETWORK_LICENSED", {"scip", "gurobi"})
    socket_path = os.path.join(tempfile.mkdtemp(prefix="broker", dir="/tmp"), "s.sock")
    broker = multiprocessing.get_context("fork").Process(target=solvers.serve, args=(socket_path, ["scip"]))
    broker.start()
    try:
        for _ in range(200):
            if os.path.exists(socket_path):
                break
            time.sleep(0.05)
        assert solvers._brokered(socket_path, "scip", path, 10, {})["status"] == "optimal"
    finally:
        broker.terminate()
        broker.join(10)
    assert broker.exitcode == 0 and not os.path.exists(socket_path)




# ------------------------------------------------------------------------------------------------------------- BRISK
# BRISK's logs as it prints them (BRISK 1.7, one thread): the summary block the adapter reads.
BRISK_OPTIMAL = """BRISK 1.7
Problem:  1,139 equality constraints, 1 semidefinite block (largest of order 68)
Method: interior-point method, self-dual embedding, HKM direction
------------------------------------------------------------------------------------------
Summary
  Problem as read:   1,139 equality constraints, 1 semidefinite block (largest of order 68)
  Preprocessing:     none applied
  Solve:             interior-point method: self-dual embedding, HKM direction, 6 iterations
  Time:              3.43 s (presolve 0.50 s, solve 2.93 s)
  Number of threads: 1 (at most 1 as set by the user)
  Status:            OPTIMAL
  Objective:         primal <C,X> = 6.9523900693e+02, dual b'y = 6.9523899866e+02
  DIMACS errors:     pinf 4.2e-17, X>=0 0.0e+00, dinf 0.0e+00, Z>=0 3.7e-11, gap 5.9e-09,
                     compl 5.9e-09
Solved to DIMACS error 5.9e-09
"""
BRISK_REDUCED = """BRISK 1.7
Summary
  Solve:             interior-point method: self-dual embedding, HKM direction, 16 iterations
  Time:              21.43 s (presolve 0.68 s, solve 20.74 s)
  Status:            SOLVED TO REDUCED ACCURACY (DIMACS error 1.5e-07)
                     likely cause: X is large (trace 4.1e+05), so the small violation 3e-08 of Z >=
                     0 can move the objective by about 9e-05, although the two objective values
                     agree to 3e-09
  Objective:         primal <C,X> = -1.3440879257e+02, dual b'y = -1.3440879184e+02
"""
BRISK_NUMERICAL = BRISK_REDUCED.replace("SOLVED TO REDUCED ACCURACY (DIMACS error 1.5e-07)",
                                        "NUMERICAL DIFFICULTIES (DIMACS error 2.3e-06)")
BRISK_INFEASIBLE = """BRISK 1.7
Summary
  Method:            interior-point method: self-dual embedding, HKM direction, 40 iterations
  Time:              25.27 s (presolve 0.02 s, solve 25.25 s)
  Verdict:           the problem is primal infeasible (no X >= 0 with A(X) = b)
                     certified: the returned y proves it on the problem as read (b'y > 0, A'y <= 0,
                     to a relative error of 6.0e-10)
  Status:            PRIMAL INFEASIBLE
"""


@pytest.mark.parametrize("text, code, status, extra", [
    (BRISK_OPTIMAL, 0, "optimal", {"primal": 695.23900693, "dual": 695.23899866, "seconds": 3.43, "iterations": 6}),
    (BRISK_REDUCED, 10, "other", {"imprecise": True, "numerical": False, "primal": -134.40879257, "iterations": 16}),
    (BRISK_NUMERICAL, 14, "other", {"imprecise": False, "numerical": True}),
    (BRISK_INFEASIBLE, 11, "infeasible", {"primal": None, "seconds": 25.27, "iterations": 40}),
    (BRISK_INFEASIBLE.replace("PRIMAL INFEASIBLE", "DUAL INFEASIBLE"), 12, "unbounded", {}),
    ("BRISK 1.7\nProblem: 3 equality constraints\n", 15, "time_limit", {"raw_status": "TIME LIMIT", "primal": None}),
    ("BRISK 1.7\n", 13, "other", {"raw_status": "ITERATION LIMIT"}),
])
def test_brisk_s_log_gives_its_status_objectives_time_and_iterations(text, code, status, extra):
    found = solvers.parse_brisk(text, code)
    assert found["status"] == status and found["version"] == "1.7" and found["exit_code"] == code
    for key, value in extra.items():
        assert found[key] == (pytest.approx(value) if isinstance(value, float) else value), key


def test_brisk_s_solution_file_gives_each_block_whole():
    text = "1 1 1 2.5\n1 1 2 -0.5\n1 2 2 1.25\n2 2 2 3\n"
    assert solvers.read_brisk_x(text, [2, -3]) == [[[2.5, -0.5], [-0.5, 1.25]], [0.0, 3.0, 0.0]]


def fake_brisk(tmp_path, monkeypatch, log: str, code: int, x: str = ""):
    """A stand-in for the BRISK program: prints the log, writes the solution file it is asked for and ends with the
    code; the arguments of each call go to calls.txt."""
    calls = tmp_path / "calls.txt"
    (tmp_path / "log.txt").write_text(log)
    (tmp_path / "x.txt").write_text(x)
    script = tmp_path / "brisk"
    script.write_text(f"""#!/bin/bash
echo "$@" >> {calls}
cat {tmp_path / 'log.txt'}
while [ $# -gt 0 ]; do if [ "$1" = "-x" ]; then cp {tmp_path / 'x.txt'} "$2"; fi; shift; done
exit {code}
""")
    script.chmod(0o755)
    monkeypatch.setenv("OPTLIB_BRISK", str(script))
    return calls


def test_the_brisk_adapter_reports_the_sdpa_objective_and_y_and_sdp_the_model_s_objective(tmp_path, monkeypatch):
    from instance_factory import sdp

    monkeypatch.setenv("OPTLIB_JOB_ID", "test")
    model = tmp_path / "model.dat-s"
    # minimize 2 + 3 Y11 written as maximize -3 Y11 (sign -1, constant 2): the file's comment states both.
    model.write_text('"model: maximize <F0, Y> subject to <Fi, Y> = ci, Y positive semidefinite\n'
                     '"objective of the model: -1 * <F0, Y> + 2\n1\n2\n2 -1\n1.0\n0 1 1 1 -3.0\n1 1 1 1 1.0\n')
    calls = fake_brisk(tmp_path, monkeypatch, BRISK_OPTIMAL, 0, "1 1 1 1\n2 1 1 0.5\n")
    assert solvers.brisk_binary() == tmp_path / "brisk" and "brisk" in solvers.available()
    found = solvers.solve_brisk(model, 60)
    assert set(solvers.RESULT_KEYS) <= set(found) and found["solver"] == "brisk" and found["version"] == "1.7"
    assert found["status"] == "optimal" and found["objective"] == pytest.approx(-695.23900693)
    assert found["dual_bound"] == pytest.approx(-695.23899866) and found["seconds"] == 3.43 and found["nodes"] == 6
    assert found["values"] == {"blocks": [[[1.0, 0.0], [0.0, 0.0]], [0.5]]}
    assert calls.read_text().split()[:5] == [str(model), "-threads", "1", "-timelimit", "60"]
    # Any solver named for an SDPA file but COPT goes to BRISK; the model's objective has its sign and constant.
    solved = solvers.solve("scip", model, 60, with_values=False)
    assert solved["solver"] == "brisk" and solved["objective"] == pytest.approx(-1 * -695.23900693 + 2)
    assert solved["sense"] == "minimize" and solved["values"] is None
    # A reduced-accuracy solution, and a point BRISK returns with numerical difficulties, are imprecise for the SDP
    # check, which judges them; numerical trouble without a point leaves no solution.
    fake_brisk(tmp_path, monkeypatch, BRISK_REDUCED, 10, "1 1 1 1\n")
    imprecise = sdp.solve(model, 60)
    assert imprecise["status"] == "imprecise" and imprecise["objective"] == pytest.approx(134.40879257)
    assert imprecise["dual_bound"] is None and imprecise["blocks"]
    fake_brisk(tmp_path, monkeypatch, BRISK_NUMERICAL, 14, "1 1 1 1\n")
    trouble = sdp.solve(model, 60)
    assert trouble["numerical"] and trouble["status"] == "imprecise" and trouble["blocks"]
    fake_brisk(tmp_path, monkeypatch, "\n".join(line for line in BRISK_NUMERICAL.splitlines()
                                                 if "Objective" not in line), 14)
    trouble = sdp.solve(model, 60)
    assert trouble["numerical"] and trouble["status"] == "other" and trouble["blocks"] == []
    fake_brisk(tmp_path, monkeypatch, BRISK_INFEASIBLE, 11)
    assert solvers.solve("brisk", model, 60)["status"] == "infeasible"
    fake_brisk(tmp_path, monkeypatch, "brisk: cannot read model.dat-s\n", 2)
    with pytest.raises(ValueError, match="BRISK ended with exit code 2: brisk: cannot read"):
        solvers.solve_brisk(model, 60)
    with pytest.raises(ValueError, match="SDPA files"):
        solvers.solve_brisk(tmp_path / "model.mps", 60)


def test_brisk_is_listed_built_from_its_pinned_commit_and_the_default_sdp_solver(tmp_path, monkeypatch, capsys):
    from instance_factory import sdp

    monkeypatch.setenv("OPTLIB_BRISK", str(tmp_path / "missing"))
    assert solvers.brisk_binary() is None and "brisk" not in solvers.available()
    row = next(row for row in solvers.status() if row["solver"] == "brisk")
    assert row["installed"] is False and row["install"] == "python -m instance_factory solvers install brisk"
    with pytest.raises(ValueError, match="solvers install brisk"):
        solvers.solve_brisk(tmp_path / "model.dat-s", 10)
    with pytest.raises(ValueError, match="built from its source"):
        solvers.requirement("brisk")
    solvers.main(["install", "brisk", "--dry-run", "--prefix", str(tmp_path / "env")])
    printed = capsys.readouterr().out
    assert f"Building BRISK {solvers.BRISK_COMMIT[:8]}" in printed and str(tmp_path / "env" / "bin" / "brisk") in printed
    assert "ARCHFLAG=-m" in printed and "native" not in printed
    assert solvers.SDP_SOLVERS[0] == sdp.SOLVER == "brisk" and "copt" in solvers.SDP_SOLVERS
    # A run of the SDP collection validates with BRISK and needs no license broker; COPT stays selectable.
    assert solvers.brokered({"collection": "sdp", "solver": {"name": "brisk"}}) == []
    assert solvers.brokered({"collection": "sdp", "solver": {"name": "copt"}}) == ["copt"]
