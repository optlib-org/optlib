# Routing and spectrum assignment in elastic optical networks

For each demand $k \in K$, choose a route from $o_{k}$ to $d_{k}$ using $x_{k,e,a}$ and assign the same block of $w_{k}$ consecutive slots starting at $f_{k}$ on every fiber of that route. Minimize the highest occupied slot position $p$. Each route's length must stay within its transmission reach $R_{k}$, and demands sharing a fiber must use disjoint blocks regardless of direction.

- Entry: `routing-spectrum-assignment/eb6ed72bee3b`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Sites sit in two rows with random offsets, each complete cell has one random diagonal fiber, and fiber lengths follow from the site coordinates. Demands favor well-connected endpoints within three hops and take slot widths in shuffled batches. A demand's shortest distance plus a random margin decides which fiber directions pass its reach test, and a first-fit assignment on shortest paths sets the spectrum width, with adjustable headroom.
- Reference: Hadhbi, Kerivin, Wagler (2019). [A novel integer linear programming model for routing and spectrum assignment in optical networks](https://annals-csis.org/proceedings/2019/drp/pdf/188.pdf).
- Defined by: Hadhbi et al. (2019), [A novel integer linear programming model for routing and spectrum assignment in optical networks](https://annals-csis.org/proceedings/2019/drp/pdf/188.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `headroom_percent` | difficulty | 0 | 0–100 | Percentage of the gap from the planted peak to the scaled benchmark spectrum supplied as spare slots. Zero gives the tightest capacity. |
| `requests` | size | 12 | 2–240 | Number of demand occurrences, including repeated endpoint pairs. |
| `sites` | size | 3 | 3–48 | Number of physical optical sites. |
| `width_cap` | data | 3 | 3–9 | Largest width in the selected n6s9 traffic alphabet. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 299 variables, and the median solve over 3 seeds takes 21.2 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `requests=2`, `sites=3` | 23 | 26 |
| 0.25 | `requests=3`, `sites=3` | 42 | 47 |
| 0.5 | `requests=6`, `sites=3` | 95 | 116 |
| 0.75 | `requests=9`, `sites=3` | 191 | 183 |
| 1 | `requests=12`, `sites=3` | 303 | 386 |
| 1.5 | `requests=18`, `sites=4` | 561 | 910 |
| 2 | `requests=24`, `sites=6` | 851 | 1,163 |
| 3 | `requests=36`, `sites=9` | 2,146 | 3,712 |
| 4 | `requests=48`, `sites=12` | 3,114 | 3,433 |
| 6 | `requests=72`, `sites=18` | 6,002 | 7,137 |
| 8 | `requests=96`, `sites=24` | 10,605 | 11,427 |
| 12 | `requests=144`, `sites=36` | 20,378 | 14,994 |
| 16 | `requests=192`, `sites=48` | 34,755 | 19,327 |
| 24 | `requests=288`, `sites=72` | 71,852 | 28,130 |
| 32 | `requests=384`, `sites=96` | 125,494 | 42,014 |
| 48 | `requests=576`, `sites=144` | 271,017 | 60,040 |
| 64 | `requests=768`, `sites=192` | 477,426 | 79,599 |

## Generate instances

```bash
python library/generate.py routing-spectrum-assignment --seeds 1-10 --out instances/
python library/generate.py routing-spectrum-assignment --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
