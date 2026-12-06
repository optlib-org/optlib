# Weighted set multicover

Choose each candidate set $S_{j}$ at most once, using $x_{j}=1$ if selected and $x_{j}=0$ otherwise, to minimize total cost $\sum_{j \in J} c_{j} x_{j}$. Each element $i \in I$ must belong to at least $r_{i}$ selected sets.

- Entry: `set-multicover-description/cb7664155605`; class: Covering, partitioning and assignment
- Level: Scenario. Instances are built from a simulated application, following its rules. Elements have random locations around district centers and random workloads, and each element is grouped with random combinations of its nearest neighbors. A set costs 10 plus its total workload and its east–west and north–south spans, and each element must be covered by a given share of the sets containing it, rounded up.
- Reference: Vazirani (2001). [Approximation Algorithms](https://www.ics.uci.edu/~vazirani/book.pdf).
- Defined by: Vazirani (2001), [Approximation Algorithms](https://www.ics.uci.edu/~vazirani/book.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n_elements` | size | 96 | 12–640 | Number of elements in the universe. Increasing it also increases the number of elements from which candidate sets are generated. |
| `required_share` | difficulty | 0.5 | 0.1–0.8 | Fraction of locally available coverage used to calculate each requirement. Increasing it weakly tightens every coverage row for a fixed pool. |
| `sets_per_element` | difficulty | 3 | 3–12 | Number of distinct candidate proposals sampled around each element. Larger values give more overlapping choices. A final set can serve several elements. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 287 variables, and the median solve over 3 seeds takes 11.62 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_elements=12` | 35 | 12 |
| 0.25 | `n_elements=24` | 71 | 24 |
| 0.5 | `n_elements=48` | 144 | 48 |
| 0.75 | `n_elements=72` | 213 | 72 |
| 1 | `n_elements=96` | 285 | 96 |
| 1.5 | `n_elements=144` | 427 | 144 |
| 2 | `n_elements=192` | 572 | 192 |
| 3 | `n_elements=288` | 857 | 288 |
| 4 | `n_elements=384` | 1,143 | 384 |
| 6 | `n_elements=576` | 1,714 | 576 |
| 8 | `n_elements=768` | 2,285 | 768 |
| 12 | `n_elements=1152` | 3,421 | 1,152 |
| 16 | `n_elements=1536` | 4,557 | 1,536 |
| 24 | `n_elements=2304` | 6,850 | 2,304 |
| 32 | `n_elements=3072` | 9,153 | 3,072 |
| 48 | `n_elements=4608` | 13,701 | 4,608 |
| 64 | `n_elements=6144` | 18,259 | 6,144 |
| 96 | `n_elements=9216` | 27,426 | 9,216 |
| 128 | `n_elements=12288` | 36,537 | 12,288 |

## Generate instances

```bash
python library/generate.py set-multicover-description --seeds 1-10 --out instances/
python library/generate.py set-multicover-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
