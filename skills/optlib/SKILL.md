---
name: optlib
description: Generate benchmark instances of optimization problems with OPTLIB and check solutions against each problem's rules. OPTLIB holds instance generators for MILP, convex and nonconvex QP, MIQP, QUBO and SDP problems from applications such as scheduling, routing, energy, location and network design. Use when the user wants test or benchmark instances of an optimization problem, looks for a problem by application or problem type, needs instances of a given size, works with OPTLIB's data.json, model.mps, model.qps or model.dat-s files, or wants to know whether a solution is feasible and what its objective value is.
---

# OPTLIB

OPTLIB is a library of instance generators for optimization problems. Each problem has a generator, which turns a seed
and parameter values into one instance, and a checker, which tests a solution against the rules of the problem. An
instance is written as `data.json` (the instance data) and a model file in a standard format.

- Website: https://optlib.org (one page per problem, and the Usage page)
- Repository: https://github.com/optlib-org/optlib

Paths below that start with `scripts/` or `references/` are relative to this skill's folder.

## 1. Find a problem

Search the catalog with the bundled script. It uses only the Python standard library, reads the catalog of an OPTLIB
clone when it runs inside one, and otherwise downloads the published catalog.

```bash
python scripts/find_problems.py crew scheduling            # every word must match the name, title or statement
python scripts/find_problems.py --collection milp --class energy
python scripts/find_problems.py --level scenario --checker
python scripts/find_problems.py --show air05               # one problem in full, with its download link
```

- Collections, by the form of the model: `milp`, `convex-qp`, `nonconvex-qp`, `miqp`, `qubo`, `sdp`.
- Classes, by application: the script prints them after each search (scheduling, transportation, energy, …).
- Levels, by how instances are made. **Scenario**: built from a simulated application, following its rules.
  **Synthetic**: drawn from a random model or a mathematical construction. **Imitation**: copies the structure and
  statistics of an existing instance, or the problem has no available source. When the user wants realistic
  instances, prefer Scenario.

`--show` prints the problem statement, the reason for its level, the size at the defaults and along the scale, the
parameters, and the fields of the data and of a solution. Read it before you choose a problem. When several problems
fit, show the user the candidates with their collection, level and size instead of picking one silently. When none
fits, say so: the OPTLIB workflow can build a generator for a new problem (the Customize pages of the website).

## 2. Get the generator

Either one problem or the whole library:

```bash
# One problem: the download link from --show
curl -LO https://optlib.org/library/<collection>/<family>/<family>.zip
unzip <family>.zip -d <family> && cd <family>
python generate.py --describe

# Every problem: run from the root of a clone, naming the problem
git clone https://github.com/optlib-org/optlib.git && cd optlib
python library/generate.py <family> --describe
```

The commands below are written for a problem folder (`python generate.py …`). In a clone, write
`python library/generate.py <family> …` instead. Generators need Python 3.10 or later and the packages they import:
`pip install pyscipopt numpy` covers every problem. Ask the user before installing packages into an environment you did
not create.

## 3. Read the problem

`python generate.py --describe` prints the problem, its parameters with defaults and ranges, the model size that each
scale factor gives, the fields of `data.json` and the fields of a solution. Every size and field decision below
depends on this output, so run it first.

## 4. Generate instances

```bash
python generate.py --seeds 1-10                           # defaults, seeds 1 to 10
python generate.py --scale 4 --seeds 1-10 --out instances/
python generate.py --set aircraft=8 --seeds 1,2,3    # air05: one parameter
```

| Option | Effect |
| --- | --- |
| `--seeds 1-10` | A range, a list such as `3,7,9`, or both (`1-5,10`). One instance per seed. Default `1-5`. |
| `--scale F` | Multiplies the default of every size parameter by F, up to 1024. Integer sizes are rounded. |
| `--set NAME=VALUE` | Sets one parameter; repeatable; applied after `--scale`. The value must lie in the parameter's range, except that a size parameter may exceed its maximum. |
| `--out DIR` | Output folder. Default `instances`. |
| `--format data\|model` | Writes only `data.json` or only the model file. Default both. |

Choosing a size:

- The defaults give a small instance that is not quick to solve. `--show` reports their median solve time.
- To reach a target size, pick the scale factor from the table in `--describe` (or `--show`) whose variable and
  constraint counts are closest to the target. For a factor beyond the table, generate one seed first and look at
  the model size before generating many.
- Parameters that are not size parameters keep their defaults unless the user asks to change them.

The same problem, seed and parameters always give the same instance. Each seed gets
`<out>/<family>/seed_<N>/` with `data.json`, `instance.json` (problem, generator version, seed, scale, parameter
values) and the model file. Keep `instance.json` with any results so that the instance can be regenerated.

## 5. Solve and check

The model file follows a standard format: `model.mps` (MPS) for MILP, `model.qps` (QPS) for the QP, MIQP and QUBO
collections, and `model.dat-s` (SDPA sparse) for SDP. Most solvers read these files directly. Read
[references/formats.md](references/formats.md) before writing a parser or comparing objective values: it covers the
objective constant, the QUADOBJ convention and the sign of the SDPA objective.

`data.json` usually contains `feasibility_witness`, a feasible solution built into the instance. It is not one of the
data fields and is usually not optimal. Remove it before giving the data to a method under test, such as a heuristic
or another agent that reads `data.json`.

To check a solution:

1. Write `solution.json`, one JSON object whose keys are the solution fields that `--describe` lists. Its values are
   the problem's decisions, not the model's variables. For example, a solution of air05 is
   `{"pairing_selected": [0, 1, 0, ...]}`, with one value per candidate pairing.
2. To turn a solver's solution into these fields, read `generator.py`. The names of the model's variables carry the
   indices of the data (air05 names the variable of pairing p `x_p`), and the generator shows which variable stands
   for which decision.
3. Run the checker on the seed's folder (or its `data.json`):

```bash
python generate.py --check instances/<family>/seed_1 solution.json
```

It prints `Feasible` with the objective value, or `Infeasible` with up to 20 violated requirements. The exit status
is 0 for a feasible solution and 1 otherwise.

## Reporting

When you report instances or results to the user, give each problem as `<collection>/<family>` with its level, the
seeds and the scale or parameters used, and the model size (variables, constraints). Link the problem's page,
`https://optlib.org/library/<collection>/<family>`, which shows its formulation and sources.
