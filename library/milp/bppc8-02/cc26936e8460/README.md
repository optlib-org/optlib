# Strip packing with horizontal contiguity and minimum peak load

For each item $j \in J$, choose one legal starting column $p \in P_{j}$ by setting $x_{j,p}=1$. The item contributes its height $h_{j}$ to each of the $w_{j}$ consecutive columns it covers. The objective is to minimize the maximum total height $z$ over all columns $q \in Q$, with vertical positions left unspecified.

- Entry: `bppc8-02/cc26936e8460`; class: Packing, cutting and knapsack
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The item count and strip width are fixed. Each rectangle's width is uniform on one of two equally likely ranges and its height comes from a weighted list; the width decides which starting columns fit, and the height is the load it adds to each column it covers.
- MIPLIB instance: [bppc8-02](https://miplib.zib.de/instance_details_bppc8-02.html)
- Defined by: Côté et al. (2014), [Combinatorial Benders’ Cuts for the Strip Packing Problem](https://smp.uq.edu.au/files/1954/combinatorial-benders-project.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_items` | size | 48 | 3–160 | Number of fixed-orientation rectangles in the cutting order. |
| `strip_width` | size | 97 | 4–192 | Number of adjacent unit-width columns in the stock strip. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 2,390 variables, and the median solve over 3 seeds takes 6.86 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_items=6`, `strip_width=12` | 40 | 18 |
| 0.25 | `num_items=12`, `strip_width=24` | 156 | 36 |
| 0.5 | `num_items=24`, `strip_width=48` | 571 | 72 |
| 0.75 | `num_items=36`, `strip_width=73` | 1,246 | 109 |
| 1 | `num_items=48`, `strip_width=97` | 2,433 | 145 |
| 1.5 | `num_items=72`, `strip_width=146` | 5,414 | 218 |
| 2 | `num_items=96`, `strip_width=194` | 9,762 | 290 |
| 3 | `num_items=144`, `strip_width=291` | 21,365 | 435 |
| 4 | `num_items=192`, `strip_width=388` | 37,914 | 580 |
| 6 | `num_items=288`, `strip_width=582` | 81,955 | 870 |
| 8 | `num_items=384`, `strip_width=776` | 149,442 | 1,160 |

## Generate instances

```bash
python library/generate.py bppc8-02 --seeds 1-10 --out instances/
python library/generate.py bppc8-02 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity 0.9299.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.
