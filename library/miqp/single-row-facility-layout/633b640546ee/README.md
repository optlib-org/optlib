# Single-row facility layout

Choose the order of facilities of lengths $\ell_{i}$ placed end to end along a line. Each binary decision $x_{i,j}$ specifies which of two facilities lies to the left, and transitivity constraints ensure that these decisions form a consistent order. The objective minimizes the sum of centre-to-centre distances weighted by the traffic $c_{i,j}$ between each pair.

- Entry: `single-row-facility-layout/633b640546ee`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. Departments have random integer lengths from 2 to 12 and are assigned to production cells in rotation. Each product plan visits three distinct departments drawn from one cell or from the whole plant, and its random batch count of 1 to 6 adds traffic between consecutive stops, in either direction; pairs that no plan connects have zero traffic.
- Reference: Amaral, Letchford (2013). [A polyhedral approach to the single row facility layout problem](https://www.lancaster.ac.uk/staff/letchfoa/articles/2013-srflp.pdf).
- Defined by: Amaral and Letchford (2013), [A polyhedral approach to the single row facility layout problem](https://www.lancaster.ac.uk/staff/letchfoa/articles/2013-srflp.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_facilities` | size | 14 | 6–160 | Number of departments in the plant. It determines the number of lengths, pairwise decisions, and transitivity triples. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 91 variables, and the median solve over 3 seeds takes 20.56 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_facilities=6` | 15 | 40 |
| 0.5 | `num_facilities=7` | 21 | 70 |
| 0.75 | `num_facilities=10` | 45 | 240 |
| 1 | `num_facilities=14` | 91 | 728 |
| 1.5 | `num_facilities=21` | 210 | 2,660 |
| 2 | `num_facilities=28` | 378 | 6,552 |
| 3 | `num_facilities=42` | 861 | 22,960 |
| 4 | `num_facilities=56` | 1,540 | 55,440 |
| 6 | `num_facilities=84` | 3,486 | 190,568 |
| 8 | `num_facilities=112` | 6,216 | 455,840 |
| 12 | `num_facilities=168` | 14,028 | 1,552,432 |
| 16 | `num_facilities=224` | 24,976 | 3,696,448 |

## Generate instances

```bash
python library/generate.py single-row-facility-layout --seeds 1-10 --out instances/
python library/generate.py single-row-facility-layout --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
