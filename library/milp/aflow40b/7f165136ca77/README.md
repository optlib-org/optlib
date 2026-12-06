# Minimum-cost capacitated spanning arborescence

Choose which arcs to install ($x_{a}$) and how much flow to send on each ($f_{a}$) to form a directed tree from the supply root to every demand site, minimizing total installation cost $\sum_{a \in A} c_{a} x_{a}$. Each site $v \in S$ has exactly one installed incoming arc and retains its demand $d_{v}$ from the incoming flow. Each arc satisfies $f_{a} \le u_{a} x_{a}$.

- Entry: `aflow40b/7f165136ca77`; class: Network design and telecommunications
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines the problem behind aflow40b: MIPLIB gives a 40-node graph whose rows fit one parent choice and one flow balance per node, and the arborescence papers use other demands, capacities and costs. Instances copy the structure of the original, with its groups of variables and rows in the same proportions, and their flows, arc capacities and costs follow that instance, since no source states the conditions they must meet.
- MIPLIB instance: [aflow40b](https://miplib.zib.de/instance_details_aflow40b.html)
- Defined by: [MIPLIB 2017 instance aflow40b](https://miplib.zib.de/instance_details_aflow40b.html). The original instance itself: no retrieved source states the problem, so its structure defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `nodes` | size | 40 | 6–320 | Number of network vertices including the supply root. Increasing it adds demand sites and candidate connections. |

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `nodes=6` | 44 | 32 |
| 0.25 | `nodes=10` | 146 | 91 |
| 0.5 | `nodes=20` | 650 | 363 |
| 0.75 | `nodes=30` | 1,514 | 815 |
| 1 | `nodes=40` | 2,738 | 1,447 |
| 1.5 | `nodes=60` | 6,266 | 3,251 |
| 2 | `nodes=80` | 11,234 | 5,775 |
| 3 | `nodes=120` | 25,490 | 12,983 |
| 4 | `nodes=160` | 45,506 | 23,071 |
| 6 | `nodes=240` | 102,818 | 51,887 |
| 8 | `nodes=320` | 183,170 | 92,223 |
| 12 | `nodes=480` | 412,994 | 207,455 |

## Generate instances

```bash
python library/generate.py aflow40b --seeds 1-10 --out instances/
python library/generate.py aflow40b --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9998.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
