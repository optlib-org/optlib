# Agent-generated Optimization Problem Library

Instance generators written and validated by the [OPTLIB](../README.md) workflow, grouped into collections by the form
of the problem. [`collections.json`](collections.json) defines the collections: each one's id (its folder here and its
address on the website, `/library/<id>`), acronym and title, the form of its problems in words and as a formulation in
LaTeX, and the files each seed writes. The website and `scripts/export_library.py` list every collection it names, a
collection without entries too, and each collection's page sets its formulation.

| Collection | Problem form | Files of each seed |
| --- | --- | --- |
| [milp](milp/README.md): mixed-integer linear programs | A linear objective under linear constraints, with some of the variables restricted to integer values | `data.json`, `model.mps` (MPS) |
| [convex-qp](convex-qp/README.md): convex quadratic programs | A convex quadratic objective under linear constraints, over continuous variables | `data.json`, `model.qps` (QPS: MPS with a QUADOBJ section that holds the lower triangle of the objective's quadratic matrix) |
| [nonconvex-qp](nonconvex-qp/README.md): nonconvex quadratic programs | A nonconvex (indefinite or concave) quadratic objective under linear constraints, over continuous variables, solved to global optimality | `data.json`, `model.qps` (QPS, as above) |
| [miqp](miqp/README.md): mixed-integer quadratic programs | A quadratic objective, convex or not, under linear constraints, with some variables restricted to binary or integer values | `data.json`, `model.qps` (QPS, as above) |
| [qubo](qubo/README.md): quadratic unconstrained binary optimization | A quadratic objective over binary variables, without constraints | `data.json`, `model.qps` (QPS, as above) |
| [sdp](sdp/README.md): semidefinite programs | A linear objective over positive semidefinite matrix variables under linear constraints | `data.json`, `model.dat-s` (SDPA sparse format) |

The workflow writes MILP generators, which go to `milp/`, QP generators (`convex-qp/`, `nonconvex-qp/`, `miqp/` or `qubo/`: QUBO when every variable is binary and there is no constraint, MIQP when some variable is integer, else by the curvature of the objective, as validation measures them) and SDP generators (`sdp/`). Each entry is a Python module with `generate_data(seed, profile)` and `build_model(data)`, its specification, the
formulation it builds, how each data field is drawn and on what basis (a parameter, a rule a source states, a fit to
the original MIPLIB instance, or an assumption), its declared parameters with their validated ranges, defaults chosen
to be small but not quick to solve, and the sizes and nonzero patterns of its models along a scale factor. A workflow
run publishes its accepted generator as such an entry in the run's `publish/` folder (see
[EVALUATION.md](../EVALUATION.md#publishing-an-accepted-run)); `library install RUN` puts that entry into its
collection. An entry contributed through a pull request or a problem request records its contributor in
`contributor.json` (`{"github": "<handle>", "contribution": "pull request"}`, or `"issue request"` with the issue's
`"issue"` number), which the website does not show. Instances
are generated on demand from seeds with [`generate.py`](generate.py), which needs only Python and what the generator
imports (PySCIPOpt, NumPy):

```bash
python library/generate.py --list
python library/generate.py reblock115 --describe
python library/generate.py reblock115 --seeds 1-20 --out instances/ [--set n_periods=8] [--format data]
python library/generate.py reblock115 --scale 4 --seeds 1-20 --out instances/
```

`--scale FACTOR` multiplies every size parameter's default by the factor, up to 1024 (rounded, at least its
minimum, past its declared maximum when the factor takes it there); each entry's `scale.json` lists the sizes the
factors within the declared ranges build. Each seed gives `data.json` (the instance data), `model.mps` and
`instance.json` (entry, generator hash, seed, scale and profile). The website's download of an entry is a folder
named after the family with `generate.py` and the entry's files, where `python generate.py --scale 4 --seeds 1-10
--out instances/` runs as it is. How entries are selected, revised and measured:
[EVALUATION.md](../EVALUATION.md#problem-library).

## Levels

Every entry, in every collection, carries a level that indicates how its instances are generated. The level is
determined by two criteria: whether every composite object of an instance (a crew pairing, a route, a cutting pattern)
satisfies the conditions that define it, and whether the instance is derived from a simulated real-world scenario. A
problem that no source defines is classified as Imitation. The level is assessed from the entry's data rules, each
verified against the generator's code, and from its generate_data function:

| Level | Name | How the instances are made |
| --- | --- | --- |
| 1 | Scenario | A simulated real-world scenario comes first, and the model's objects and numbers follow from it through the application's rules |
| 2 | Synthetic | Every object is genuine, but the instance comes from a random model or a mathematical construction rather than a real-world scenario |
| 3 | Imitation | The instance imitates an original instance's statistics: its composite objects are drawn without the conditions that define them, or no source defines the problem at all |

The entry's `metadata.json` records the level with the reason for that entry (`level`), and the website filters
problems by it.

## Defining sources

Every problem is defined from a publication or other document that states it, found before any model. A MIPLIB
instance page is a reference for size and structure only. An entry records that source with its citation and its
relation to the instance (`definition` in `metadata.json`), and its README and page name them under "Defined by":

| Relation | The source |
| --- | --- |
| `cited` | The publication MIPLIB cites for this instance: on its instance page, or in the MIPLIB paper that introduced it |
| `same_authors` | A publication by the authors of the cited publication, on the same application |
| `submitter` | The instance submitter's own description or model of the problem |
| `problem_class` | A definition of the problem class the instance belongs to |
| `other` | A document that states the same problem |
| `task` | The task's own description, for a task without a MIPLIB instance |

An entry whose model does not solve the problem it names is withdrawn (`withdrawn` in `metadata.json`, with the
reason): it stays in the collection until a new version replaces it, and the website does not list it.

## Trivial instances

An instance is judged trivial by its structure and by whether its problem stays easy as the scale factor makes it
larger, not by how fast one solver finishes a small default instance. [`triviality.json`](triviality.json) lists the
criteria, each with its rule, how it is measured, its threshold, the collections it applies to and its action. A
criterion whose action is `fail` fails the pull request check (`scripts/check_contribution.py`), and one whose action
is `warn` is reported to the reviewers; `scripts/check_contribution.py --audit` measures the criteria on every
installed entry.

## License

The data and text of the library, which include the problem statements, formulations, data rules, sources, metadata
and documentation, are released under the Creative Commons Attribution 4.0 International License (CC BY 4.0), whose
legal code is in [LICENSE](LICENSE). The code, which includes the generators and `generate.py`, is released under the
[MIT License](../LICENSE). Copyright (c) 2026 Hongpei Li, Zikai Xiong.
