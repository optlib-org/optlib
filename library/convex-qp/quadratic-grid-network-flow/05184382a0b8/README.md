# Minimum-cost flow on a square grid with quadratic arc costs

Choose signed arc flows $x_{a}$ to route ten units from the southwest corner of a square grid to the northeast corner while minimizing $\sum_{a \in A} q_{a} x_{a}^{2}$. Each node $(i,j) \in V$ must have net outflow $b_{i,j}$. The arc bounds $\underline{x}_{a} \le x_{a} \le \bar{x}_{a}$ require positive flow on perimeter arcs and between four and five units on four designated arcs.

- Entry: `quadratic-grid-network-flow/05184382a0b8`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The size sets a square grid with an arc from each node to its neighbors immediately to the right and above, a supply of 10 units at the southwest corner and an equal demand at the northeast corner. Arc positions give the quadratic costs, and arc positions and numbering give the flow bounds. Nothing is random.
- Reference: Toint (1990). [GRIDNETA](https://bitbucket.org/optrove/sif/raw/master/GRIDNETA.SIF).
- Defined by: Toint (1990), [GRIDNETA](https://bitbucket.org/optrove/sif/raw/master/GRIDNETA.SIF). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `cycle_pairs` | size | 100 | 1–200 | Pairs of cycles per orientation, giving L=2 cycle_pairs. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 215,470 variables, and the median solve over 3 seeds takes 5.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `cycle_pairs=12` | 3,348 | 2,500 |
| 0.25 | `cycle_pairs=25` | 13,870 | 10,404 |
| 0.5 | `cycle_pairs=50` | 54,404 | 40,804 |
| 0.75 | `cycle_pairs=75` | 121,704 | 91,204 |
| 1 | `cycle_pairs=100` | 215,470 | 161,604 |
| 1.5 | `cycle_pairs=150` | 483,404 | 362,404 |
| 2 | `cycle_pairs=200` | 857,604 | 643,204 |
| 3 | `cycle_pairs=300` | 1,926,804 | 1,444,804 |

## Generate instances

```bash
python library/generate.py quadratic-grid-network-flow --seeds 1-10 --out instances/
python library/generate.py quadratic-grid-network-flow --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
