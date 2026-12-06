# Lasserre moment relaxation of economic dispatch with quartic costs

The order-two relaxation chooses output moments $y_{\alpha}$ for three generators $g\in G$ over four periods $t\in T$ to minimize the sum of linear and quartic generation costs expressed in those moments. Positive semidefinite constraints encode output bounds $[\ell_{t,g},u_{t,g}]$, ramp limits $[\underline{r}_{g},\bar{r}_{g}]$, demand $d_t$ that must be met in each period, and a minimum total output $b$ for the first generator across all periods.

- Entry: `power-dispatch-moment/328d0adc2232`; class: Energy and utilities
- Level: Imitation. Instances copy the structure and statistics of an existing instance, or the problem has no available source. No available source defines this problem; its own problem statement does. Every instance has the same data: the linear costs, output and ramp limits and period demands of the HS118 test problem, with its quadratic cost coefficients applied to fourth powers, a zero lower bound for the first unit in the first period and a minimum total output of 76 for the first unit. Nothing is random.
- Reference: Lasserre (2001). [Global Optimization with Polynomials and the Problem of Moments](https://doi.org/10.1137/s1052623400366802). SIAM Journal on Optimization 11, 796–817.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_periods` | size | 4 | 4–4 | Dispatch-period count fixed by the biggs problem definition. |
| `num_units` | size | 3 | 3–3 | Generating-unit count fixed by the biggs problem definition. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 10,282 variables, and the median solve over 3 seeds takes 46.5 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 |  | 10,282 | 8,463 |

## Generate instances

```bash
python library/generate.py power-dispatch-moment --seeds 1-10 --out instances/
python library/generate.py power-dispatch-moment --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
