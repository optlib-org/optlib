# Multi-period optimal trading trajectory

Binary decisions $x_{d,n,t}$ encode integer holdings for each asset $n\in A$ in each period $t\in P$, with bit weights $f_d$ limiting each position. Starting from holdings $h_n$, the investor maximizes forecast return $\mu_{n,t}$ adjusted for portfolio risk, quadratic trading costs and permanent market impact. A squared penalty weighted by $M$ enforces full investment of $K$ units each period.

- Entry: `optimal-trading-trajectory-qubo/4bacb9fc7e6f`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The numbers of assets and periods and the holding cap fix which holding bits exist and how they interact. Assets are assigned to sectors in turn, one random asset holds the initial budget, and sampled asset characteristics and simulated market and sector histories give forecast returns, covariances, trading costs and permanent price impact.
- Reference: Rosenberg, Haghnegahdar, Goddard, Carr, Wu, Prado (2016). [Solving the Optimal Trading Trajectory Problem Using a Quantum Annealer](https://arxiv.org/pdf/1508.06182).
- Defined by: Rosenberg et al. (2016), [Solving the Optimal Trading Trajectory Problem Using a Quantum Annealer](https://arxiv.org/pdf/1508.06182). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `budget_units` | size | 7 | 1–56 | Number of indivisible investment units available each period. |
| `num_assets` | size | 8 | 1–50 | Number of assets in the investment universe. |
| `num_steps` | size | 8 | 1–40 | Number of portfolio decisions along the trading horizon. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 192 variables, and the median solve over 3 seeds takes 70.53 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `budget_units=1`, `num_assets=1`, `num_steps=1` | 1 | 0 |
| 0.25 | `budget_units=2`, `num_assets=2`, `num_steps=2` | 8 | 0 |
| 0.5 | `budget_units=4`, `num_assets=4`, `num_steps=4` | 48 | 0 |
| 0.75 | `budget_units=5`, `num_assets=6`, `num_steps=6` | 108 | 0 |
| 1 | `budget_units=7`, `num_assets=8`, `num_steps=8` | 192 | 0 |
| 1.5 | `budget_units=10`, `num_assets=12`, `num_steps=12` | 720 | 0 |
| 2 | `budget_units=14`, `num_assets=16`, `num_steps=16` | 1,536 | 0 |
| 3 | `budget_units=21`, `num_assets=24`, `num_steps=24` | 3,456 | 0 |
| 4 | `budget_units=28`, `num_assets=32`, `num_steps=32` | 7,168 | 0 |
| 6 | `budget_units=42`, `num_assets=48`, `num_steps=48` | 18,432 | 0 |
| 8 | `budget_units=56`, `num_assets=64`, `num_steps=64` | 32,768 | 0 |

## Generate instances

```bash
python library/generate.py optimal-trading-trajectory-qubo --seeds 1-10 --out instances/
python library/generate.py optimal-trading-trajectory-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.
