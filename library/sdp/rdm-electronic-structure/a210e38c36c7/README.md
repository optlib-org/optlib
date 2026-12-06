# Variational two-electron reduced density matrix optimization

The model estimates a molecule’s ground-state energy by choosing coordinates $y_{t}$ that encode the one- and two-electron density matrix entries $\gamma_{i,u}$ and $\Gamma_{i,j,u,v}$ to minimize $\sum_{t \in C} w_{t}\kappa_{t}y_{t}$. Seven families of spin blocks must be positive semidefinite. Contraction, electron-count, pair-count and total-spin constraints must hold within tolerance $\varepsilon$.

- Entry: `rdm-electronic-structure/a210e38c36c7`; class: Engineering and physical sciences
- Level: Scenario. Instances are built from a simulated application, following its rules. Each instance is a hydride at an estimated bond length, with energy coefficients computed from atom-centered orbitals. The retained orbitals and their spin labels give the matrix blocks, and the only random draws are the integration points for the electron–nucleus attraction.
- Reference: Zhao, Braams, Fukuda, Overton, Percus (2004). [The Reduced Density Matrix Method for Electronic Structure Calculations and the Role of Three-Index Representability Conditions](https://cs.nyu.edu/overton/papers/pdffiles/rdm3index.pdf).
- Defined by: Zhao et al. (2004), [The Reduced Density Matrix Method for Electronic Structure Calculations and the Role of Three-Index Representability Conditions](https://cs.nyu.edu/overton/papers/pdffiles/rdm3index.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `heavy_atom_electrons_outside_helium_core` | size | 1 | 1–11 | Heavy-atom nuclear charge minus two, from LiH through AlH. |
| `include_lithium_p_shell` | size | 0 | 0–1 | For LiH, retain the three lithium p columns of the orthogonalized STO-6G basis when set to 1. At 0 retain the Li 1s, Li 2s and H 1s columns. Other hydrides use their full basis. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 2,016 variables, and the median solve over 3 seeds takes 0.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `heavy_atom_electrons_outside_helium_core=1` | 2,016 | 1,947 |
| 1.5 | `heavy_atom_electrons_outside_helium_core=2` | 117,640 | 116,692 |
| 3 | `heavy_atom_electrons_outside_helium_core=3` | 117,640 | 116,692 |
| 4 | `heavy_atom_electrons_outside_helium_core=4` | 117,640 | 116,692 |
| 6 | `heavy_atom_electrons_outside_helium_core=6` | 117,640 | 116,692 |
| 8 | `heavy_atom_electrons_outside_helium_core=8` | 117,640 | 116,692 |

## Generate instances

```bash
python library/generate.py rdm-electronic-structure --seeds 1-10 --out instances/
python library/generate.py rdm-electronic-structure --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'trivial': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.
