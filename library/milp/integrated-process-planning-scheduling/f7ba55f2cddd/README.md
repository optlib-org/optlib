# Integrated process planning and scheduling with alternative routes

For each job $i \in I$, choose one process plan $h \in P_{i}$ using $y_{i,h}$ and assign each selected operation $j$ to one eligible machine $k \in K_{i,j}$ using $x_{i,h,j,k}$. Schedule operations with machine-dependent processing times $p_{i,j,k}$ to minimize the makespan $t$, respecting the plan’s precedence arcs $E_{i,h}$ and allowing at most one operation at a time per job and per machine.

- Entry: `integrated-process-planning-scheduling/f7ba55f2cddd`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. Each job starts as a random acyclic graph of operations, and alternative paths are added at selected edges, sometimes with required parallel steps inside them. Each choice of one alternative per split is a candidate plan with its own precedence constraints, and each operation has a random nonempty set of eligible machines, with a duration on each drawn around the operation's mean.
- Reference: Li, Zhang, He, Jia, Jiang, Huang, Ge (2024). [Solving Integrated Process Planning and Scheduling Problem via Graph Neural Network Based Deep Reinforcement Learning](https://arxiv.org/pdf/2409.00968).
- Defined by: Li et al. (2024), [Solving Integrated Process Planning and Scheduling Problem via Graph Neural Network Based Deep Reinforcement Learning](https://arxiv.org/pdf/2409.00968). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_jobs` | size | 2 | 2–20 | Jobs sharing the shop. |
| `num_machines` | size | 3 | 1–25 | Machines available to all jobs. |
| `ope_num` | other | 10 | 4–20 | Initial internal nodes per job in fixed-count mode. |
| `randomize_opes` | data | False | fixed | Enable the repository's uniform 4–20 initial count. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,606 variables, and the median solve over 3 seeds reaches the 120 s limit.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_jobs=2`, `num_machines=1` | 2,979 | 10,175 |
| 0.5 | `num_jobs=2`, `num_machines=2` | 3,598 | 11,642 |
| 1 | `num_jobs=2`, `num_machines=3` | 3,414 | 9,810 |
| 1.5 | `num_jobs=3`, `num_machines=4` | 10,154 | 27,717 |
| 2 | `num_jobs=4`, `num_machines=6` | 17,101 | 47,668 |
| 3 | `num_jobs=6`, `num_machines=9` | 48,796 | 169,143 |
| 4 | `num_jobs=8`, `num_machines=12` | 60,167 | 244,668 |
| 6 | `num_jobs=12`, `num_machines=18` | 140,556 | 788,455 |
| 8 | `num_jobs=16`, `num_machines=24` | 251,075 | 1,888,256 |
| 12 | `num_jobs=24`, `num_machines=36` | 564,417 | 6,343,057 |

## Generate instances

```bash
python library/generate.py integrated-process-planning-scheduling --seeds 1-10 --out instances/
python library/generate.py integrated-process-planning-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 1, 'unsolved': 1}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
