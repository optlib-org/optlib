# Quantum bounds on bipartite Bell inequalities

At hierarchy level $\ell$, the model chooses a positive semidefinite moment matrix $\Gamma$ to maximize the Bell score, an upper bound on the quantum value. The score weights each joint outcome probability $u_{x,a}^{\top}\Gamma v_{y,b}$ by its coefficient $c_{x,y,a,b}$. The constraints normalize the identity moment, set moments of orthogonal outcomes to zero, equate entries representing the same moment, and require nonnegative joint probabilities.

- Entry: `bell-inequality-npa-hierarchy/7d30450669b4`; class: Engineering and physical sciences
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. For CGLMP and I3322, the named inequality fixes the settings, outcomes and event scores. A random expression takes the size with the most local deterministic strategies per party within the budget and a uniform integer score from −3 to 3 for each event. In both cases, the hierarchy level decides which words are built from the outcome labels.
- Reference: Navascués, Pironio, Acín (2008). [A convergent hierarchy of semidefinite programs characterizing the set of quantum correlations](https://arxiv.org/pdf/0803.4290).
- Defined by: Navascués et al. (2008), [A convergent hierarchy of semidefinite programs characterizing the set of quantum correlations](https://arxiv.org/pdf/0803.4290). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `expression` | other | random | fixed | Task parameter fixed at its supplied value (no validated range was declared) |
| `hierarchy_level` | other | 1+AB | fixed | Task parameter fixed at its supplied value (no validated range was declared) |
| `local_strategy_budget` | size | 243 | 4–3125 | For random expressions, the budget on distinct deterministic response assignments of one party sets the actual number of measurements and outcomes. With s settings of d outcomes there are d^s assignments. The endpoints give (s,d) = (2,2) and (5,5). |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 7,381 variables, and the median solve over 3 seeds takes 10.11 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `local_strategy_budget=30` | 1,225 | 721 |
| 0.25 | `local_strategy_budget=61` | 666 | 311 |
| 0.5 | `local_strategy_budget=122` | 3,321 | 1,657 |
| 0.75 | `local_strategy_budget=182` | 14,365 | 8,341 |
| 1 | `local_strategy_budget=243` | 7,381 | 3,181 |
| 1.5 | `local_strategy_budget=364` | 14,365 | 6,961 |
| 2 | `local_strategy_budget=486` | 14,365 | 6,961 |
| 3 | `local_strategy_budget=729` | 41,905 | 19,921 |
| 4 | `local_strategy_budget=972` | 41,905 | 19,921 |
| 6 | `local_strategy_budget=1458` | 32,896 | 13,561 |
| 8 | `local_strategy_budget=1944` | 32,896 | 13,561 |
| 12 | `local_strategy_budget=2916` | 32,896 | 13,561 |
| 16 | `local_strategy_budget=3888` | 97,461 | 39,101 |
| 24 | `local_strategy_budget=5832` | 97,461 | 39,101 |
| 32 | `local_strategy_budget=7776` | 97,461 | 39,101 |
| 48 | `local_strategy_budget=11664` | 97,461 | 39,101 |
| 64 | `local_strategy_budget=15552` | 97,461 | 39,101 |
| 96 | `local_strategy_budget=23328` | 97,461 | 39,101 |
| 128 | `local_strategy_budget=31104` | 97,461 | 39,101 |
| 192 | `local_strategy_budget=46656` | 97,461 | 39,101 |
| 256 | `local_strategy_budget=62208` | 97,461 | 39,101 |
| 384 | `local_strategy_budget=93312` | 97,461 | 39,101 |
| 512 | `local_strategy_budget=124416` | 97,461 | 39,101 |
| 768 | `local_strategy_budget=186624` | 97,461 | 39,101 |
| 1024 | `local_strategy_budget=248832` | 97,461 | 39,101 |

## Generate instances

```bash
python library/generate.py bell-inequality-npa-hierarchy --seeds 1-10 --out instances/
python library/generate.py bell-inequality-npa-hierarchy --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.
