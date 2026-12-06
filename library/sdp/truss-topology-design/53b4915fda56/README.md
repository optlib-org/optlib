# Minimum-volume truss topology design with a compliance bound

Choose a nonnegative volume $t_{i}$ for each candidate bar $i \in I$ of a planar cantilever, with $t_{i}=0$ omitting the bar. Minimize total volume $\sum_{i \in I} t_{i}$ while keeping compliance at or below $\gamma$ under a unit vertical load with components $f_{j}$ applied at the midpoint of the free edge.

- Entry: `truss-topology-design/53b4915fda56`; class: Engineering and physical sciences
- Level: Scenario. Instances are built from a simulated application, following its rules. The joint budget sets a regular grid on an 8-by-1 cantilever, and each cell supplies horizontal, vertical and diagonal bars, without vertical bars along the clamped left edge. The grid geometry gives each bar's length and direction, the downward unit load acts at the midpoint of the right edge, and the material and compliance values are fixed. Nothing is random.
- Reference: Fiala, Kočvara, Stingl (2013). [PENLAB: A MATLAB solver for nonlinear semidefinite optimization](https://arxiv.org/pdf/1311.5240).
- Defined by: Fiala et al. (2013), [PENLAB: A MATLAB solver for nonlinear semidefinite optimization](https://arxiv.org/pdf/1311.5240). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `free_joint_budget` | size | 48 | 48–1024 | Target number of joints outside the clamped column. Complete columns and an odd row count preserve the rectangular mesh and the mid-height load joint. Values 336 and 880 recover the specified trto4 and trto5 grid sizes. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 4,897 variables, and the median solve over 3 seeds takes 35.7 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `free_joint_budget=48` | 4,897 | 4,753 |
| 1.5 | `free_joint_budget=72` | 10,801 | 10,585 |
| 2 | `free_joint_budget=96` | 18,659 | 18,336 |
| 3 | `free_joint_budget=144` | 40,097 | 39,621 |
| 4 | `free_joint_budget=192` | 73,417 | 72,771 |
| 6 | `free_joint_budget=288` | 166,625 | 165,600 |
| 8 | `free_joint_budget=384` | 288,253 | 286,903 |
| 12 | `free_joint_budget=576` | 667,393 | 665,281 |
| 16 | `free_joint_budget=768` | 1,157,269 | 1,154,440 |
| 24 | `free_joint_budget=1152` | 2,625,217 | 2,620,905 |

## Generate instances

```bash
python library/generate.py truss-topology-design --seeds 1-10 --out instances/
python library/generate.py truss-topology-design --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
