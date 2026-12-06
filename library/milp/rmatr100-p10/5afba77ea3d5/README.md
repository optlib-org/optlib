# Discrete p-median with a square service cost matrix

Choose exactly $h$ facilities in $I$ to close, minimizing total service cost. Each client $j\in J$ incurs the cost $d_{j,k}$ at the first rank $k$ in its cost ranking where a facility is open. Each open facility can serve any number of clients.

- Entry: `rmatr100-p10/5afba77ea3d5`; class: Location and layout
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Costs are built directly from facility rankings: either cyclic shifts of a shuffled facility order with random weights and slopes, or rankings built by swapping one open facility at a time, with the costs adjusted by the resulting service totals.
- MIPLIB instance: [rmatr100-p10](https://miplib.zib.de/instance_details_rmatr100-p10.html)
- Defined by: Goldengorin and Krushinsky (2011), [Complexity evaluation of benchmark instances for the p-median problem](https://publications.hse.ru/pubs/share/folder/7a7e475rya/57287136.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `matrix_order` | size | 36 | 8–400 | Number of candidate facilities and number of clients. A setting of 100 reproduces the reference dimensions. |
| `open_percent` | difficulty | 16 | 5–40 | Opening budget as a percentage of facility count, rounded upward to a whole facility. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,080 variables, and the median solve over 3 seeds takes 13.39 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `matrix_order=8` | 48 | 121 |
| 0.25 | `matrix_order=9` | 63 | 163 |
| 0.5 | `matrix_order=18` | 270 | 757 |
| 0.75 | `matrix_order=27` | 594 | 1,702 |
| 1 | `matrix_order=36` | 1,080 | 3,133 |
| 1.5 | `matrix_order=54` | 2,430 | 7,129 |
| 2 | `matrix_order=72` | 4,320 | 12,745 |
| 3 | `matrix_order=108` | 9,720 | 28,837 |
| 4 | `matrix_order=144` | 17,280 | 51,409 |
| 6 | `matrix_order=216` | 39,096 | 116,641 |
| 8 | `matrix_order=288` | 69,408 | 207,361 |
| 12 | `matrix_order=432` | 156,384 | 467,857 |
| 16 | `matrix_order=576` | 278,208 | 832,897 |
| 24 | `matrix_order=864` | 626,400 | 1,876,609 |

## Generate instances

```bash
python library/generate.py rmatr100-p10 --seeds 1-10 --out instances/
python library/generate.py rmatr100-p10 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity 0.8354.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
