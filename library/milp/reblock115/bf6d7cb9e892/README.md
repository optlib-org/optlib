# Multi-period open-pit mine production scheduling

Choose whether each block $i \in I$ has been mined by the end of each period $t \in P$, as recorded by $x_{i,t}$, to maximize discounted net cash flow. Extracting block $i$ in period $t$ earns $v_{i,t}$ and requires every predecessor $j \in S_i$ to be mined by that period’s end. Rock moved and ore milled must each stay within the corresponding tonnage limit $C_{t,a}$ for $a \in A$.

- Entry: `reblock115/bf6d7cb9e892`; class: Production, supply chain and natural resources
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator builds a shallow pit on a grid, where bench geometry decides which blocks must go to expose each deeper block. An ore lens of random position and size, grade variation and sampled rock densities give rock and ore tonnages and discounted extraction values, and the peak loads of a feasible full extraction schedule set the rock and ore limits of every period.
- MIPLIB instance: [reblock115](https://miplib.zib.de/instance_details_reblock115.html)
- Defined by: Bley et al. (2010), [A strengthened formulation and cutting planes for the open pit mine production scheduling problem](https://web.maths.unsw.edu.au/~froyland/bley_boland_fricke_froyland.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `capacity_margin` | difficulty | 0.0 | 0.0–0.3 | Fractional headroom above the full-extraction schedule's peak attribute loads. Larger values loosen equipment capacities. |
| `num_blocks` | size | 43 | 20–920 | Number of active cells in the shallow three-dimensional pit. Increasing it refines the horizontal block model. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 430 variables, and the median solve over 3 seeds takes 52.2 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_blocks=20` | 200 | 500 |
| 0.5 | `num_blocks=22` | 220 | 518 |
| 0.75 | `num_blocks=32` | 320 | 808 |
| 1 | `num_blocks=43` | 430 | 1,307 |
| 1.5 | `num_blocks=64` | 640 | 1,946 |
| 2 | `num_blocks=86` | 860 | 2,844 |
| 3 | `num_blocks=129` | 1,290 | 4,381 |
| 4 | `num_blocks=172` | 1,720 | 6,168 |
| 6 | `num_blocks=258` | 2,580 | 9,392 |
| 8 | `num_blocks=344` | 3,440 | 12,816 |
| 12 | `num_blocks=516` | 5,160 | 19,764 |
| 16 | `num_blocks=688` | 6,880 | 26,812 |
| 24 | `num_blocks=1032` | 10,320 | 40,708 |
| 32 | `num_blocks=1376` | 13,760 | 54,904 |
| 48 | `num_blocks=2064` | 20,640 | 83,196 |
| 64 | `num_blocks=2752` | 27,520 | 111,788 |
| 96 | `num_blocks=4128` | 41,280 | 168,772 |
| 128 | `num_blocks=5504` | 55,040 | 226,256 |
| 192 | `num_blocks=8256` | 82,560 | 341,124 |
| 256 | `num_blocks=11008` | 110,080 | 456,392 |
| 384 | `num_blocks=16512` | 165,120 | 687,128 |
| 512 | `num_blocks=22016` | 220,160 | 918,264 |
| 768 | `num_blocks=33024` | 330,240 | 1,381,236 |

## Generate instances

```bash
python library/generate.py reblock115 --seeds 1-10 --out instances/
python library/generate.py reblock115 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9934.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.
