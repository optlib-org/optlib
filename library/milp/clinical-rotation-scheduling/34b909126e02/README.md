# Clinical rotation assignment and scheduling for medical students

A medical school chooses eligible hospital placements and start weeks $x_{i,j,k,t}$ and annual contracts $z_{k,u}$ to minimize total contract fees $c_k$ and placement fees $b_{j,k}$. Each student completes every rotation once without overlap, subject to weekly start capacities $C_{j,k,t}$, at most $G$ idle weeks between rotations, and limits on regional moves. A student placed at a fixed-cost hospital $k \in F$ must complete all rotations in $J_k$ there.

- Entry: `clinical-rotation-scheduling/34b909126e02`; class: Scheduling and timetabling
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator draws regional orientation weeks and rotation orders, then builds start slots around a feasible set of student placements from rotation lengths, department intake calendars and staffing. Hospital rates and rotation lengths give the placement fees, and each fixed-cost hospital's fiscal calendar and expected enrollment help set when its contracts apply and what they cost.
- Reference: Cire, Diamant, Yunes, Carrasco (2019). [A Network-Based Formulation for Scheduling Clinical Rotations](https://utoronto.scholaris.ca/bitstreams/71e79ffc-cd59-4e76-89eb-82f065464e91/download).
- Defined by: Cire et al. (2019), [A Network-Based Formulation for Scheduling Clinical Rotations](https://utoronto.scholaris.ca/bitstreams/71e79ffc-cd59-4e76-89eb-82f065464e91/download). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_hospitals` | size | 5 | 5–40 | Affiliated hospitals. Five sites suffice for the largest cohort even with five seven-week rotations. |
| `num_students` | size | 4 | 2–350 | Students requiring complete clerkships. |
| `study_cell` | other | 37 | 0–53 | Zero-based lexicographic index into (rotation count [3,5], unique-region percent [20,40,60], fixed-cost percent [25,50,75], idle weeks [3,5,7]), last factor varying fastest. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,693 variables, and the median solve over 3 seeds takes 48.43 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_hospitals=5`, `num_students=2` | 801 | 823 |
| 0.75 | `num_hospitals=5`, `num_students=3` | 1,237 | 1,268 |
| 1 | `num_hospitals=5`, `num_students=4` | 1,677 | 1,715 |
| 1.5 | `num_hospitals=8`, `num_students=6` | 4,204 | 3,788 |
| 2 | `num_hospitals=10`, `num_students=8` | 7,583 | 6,304 |
| 3 | `num_hospitals=15`, `num_students=12` | 16,370 | 12,553 |
| 4 | `num_hospitals=20`, `num_students=16` | 30,147 | 21,644 |
| 6 | `num_hospitals=30`, `num_students=24` | 67,674 | 45,768 |
| 8 | `num_hospitals=40`, `num_students=32` | 120,302 | 78,155 |
| 12 | `num_hospitals=60`, `num_students=48` | 271,388 | 167,129 |
| 16 | `num_hospitals=80`, `num_students=64` | 481,316 | 289,178 |

## Generate instances

```bash
python library/generate.py clinical-rotation-scheduling --seeds 1-10 --out instances/
python library/generate.py clinical-rotation-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
