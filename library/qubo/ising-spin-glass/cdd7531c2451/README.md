# Ising spin glass ground state on a ring with power-law interactions

Choose a binary spin $x_{i}$ at each site $i \in V$ on a ring to maximize the sum of signed weights $w_{i,j}$ over coupled pairs $(i,j) \in E$ whose spins differ. Typical coupling strength decreases with distance according to a power law. Every binary spin assignment is feasible.

- Entry: `ising-spin-glass/cdd7531c2451`; class: Engineering and physical sciences
- Level: Scenario. Instances are built from a simulated application, following its rules. Sites are evenly spaced on a ring. Each pair's weight is a scaled standard Gaussian draw divided by the chord distance to the chosen power, rounded to an integer, and only pairs with a nonzero weight enter the model.
- Reference: Wiegele (2007). [Biq Mac Library - A collection of Max-Cut and quadratic 0-1 programming instances of medium size](https://biqmac.aau.at/biqmaclib.pdf).
- Defined by: Wiegele (2007), [Biq Mac Library - A collection of Max-Cut and quadratic 0-1 programming instances of medium size](https://biqmac.aau.at/biqmaclib.pdf). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_sites` | size | 1536 | 12–2400 | Number of physical sites on the ring. |
| `steeper_decay` | data | False | fixed | False selects the named benchmark exponent 2.5. True selects the sibling one-dimensional chain exponent 3.0. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,536 variables, and the median solve over 3 seeds takes 11.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_sites=192` | 192 | 0 |
| 0.25 | `num_sites=384` | 384 | 0 |
| 0.5 | `num_sites=768` | 768 | 0 |
| 0.75 | `num_sites=1152` | 1,152 | 0 |
| 1 | `num_sites=1536` | 1,536 | 0 |
| 1.5 | `num_sites=2304` | 2,304 | 0 |
| 2 | `num_sites=3072` | 3,072 | 0 |
| 3 | `num_sites=4608` | 4,608 | 0 |
| 4 | `num_sites=6144` | 6,144 | 0 |
| 6 | `num_sites=9216` | 9,216 | 0 |
| 8 | `num_sites=12288` | 12,288 | 0 |
| 12 | `num_sites=18432` | 18,432 | 0 |

## Generate instances

```bash
python library/generate.py ising-spin-glass --seeds 1-10 --out instances/
python library/generate.py ising-spin-glass --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 1, 'easy': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
