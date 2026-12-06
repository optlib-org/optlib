# Test scheduling on eligible machines with shared resources

For each test $i \in I$, choose one eligible machine $m \in E_{i}$ by setting $x_{i,m}=1$ and choose a nonnegative start time $s_{i}$. Minimize the makespan $z$, the time from the first start to the last finish. Each test runs without interruption for its duration $p_{i}$ and has exclusive use of its assigned machine and every resource in $Q_{i}$ throughout that time.

- Entry: `industrial-test-scheduling/5949fb5c558d`; class: Scheduling and timetabling
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Test durations are uniform from 1 to 800, about 40% of the tests get randomly chosen machine restrictions, and each test requests shared resources with probability 30%. Two tests form a potential conflict pair when they share an eligible machine or request the same resource.
- Reference: Hurley, Mossige, Simonis (2015). [Industrial Modelling Competition at CP 2015](https://www.csplib.org/Problems/prob073/assets/description.pdf).
- Defined by: Hurley et al. (2015), [Industrial Modelling Competition at CP 2015](https://www.csplib.org/Problems/prob073/assets/description.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_machines` | size | 9 | 4–50 | Number of embedded-board machines in the facility. |
| `num_resources` | size | 4 | 1–10 | Number of distinct exclusive global resources available to tests. |
| `num_tests` | size | 20 | 20–500 | Number of tests in the suite. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 713 variables, and the median solve over 3 seeds takes 11.81 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_machines=4`, `num_resources=1`, `num_tests=20` | 690 | 830 |
| 0.5 | `num_machines=4`, `num_resources=2`, `num_tests=20` | 685 | 824 |
| 0.75 | `num_machines=7`, `num_resources=3`, `num_tests=20` | 697 | 793 |
| 1 | `num_machines=9`, `num_resources=4`, `num_tests=20` | 715 | 784 |
| 1.5 | `num_machines=14`, `num_resources=6`, `num_tests=30` | 1,541 | 1,686 |
| 2 | `num_machines=18`, `num_resources=8`, `num_tests=40` | 2,660 | 2,921 |
| 3 | `num_machines=27`, `num_resources=12`, `num_tests=60` | 5,798 | 6,374 |
| 4 | `num_machines=36`, `num_resources=16`, `num_tests=80` | 10,165 | 11,166 |
| 6 | `num_machines=54`, `num_resources=24`, `num_tests=120` | 22,635 | 24,856 |
| 8 | `num_machines=72`, `num_resources=32`, `num_tests=160` | 39,963 | 43,896 |
| 12 | `num_machines=108`, `num_resources=48`, `num_tests=240` | 89,287 | 98,050 |
| 16 | `num_machines=144`, `num_resources=64`, `num_tests=320` | 158,287 | 173,832 |
| 24 | `num_machines=216`, `num_resources=96`, `num_tests=480` | 354,859 | 389,678 |

## Generate instances

```bash
python library/generate.py industrial-test-scheduling --seeds 1-10 --out instances/
python library/generate.py industrial-test-scheduling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
