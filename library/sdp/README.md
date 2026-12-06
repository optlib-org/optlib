# Semidefinite optimization (SDP)

The SDP collection of [OPTLIB](../README.md). Each problem has a linear objective over positive semidefinite matrix
variables under linear constraints. For each seed, a generator of this collection writes `data.json` (the instance
data) and `model.dat-s` (the model in SDPA sparse format: the block-diagonal objective and constraint matrices, one
nonzero entry per line).

Each entry is a generator written and validated by the OPTLIB workflow, with its declared parameters, defaults that
give a small instance that is not quick to solve, and a scale that grows every size parameter together; its README
describes the problem, the parameters and the sizes along the scale, and its `citation.json` the paper that states the
model of a problem written from a description.

```bash
python library/generate.py --list
python library/generate.py ac-optimal-power-flow-relaxation --describe
python library/generate.py ac-optimal-power-flow-relaxation --scale 4 --seeds 1-20 --out instances/
```

An entry's level says how its instances are made ([levels](../README.md#levels)):

- Scenario: Instances are built from a simulated application, following its rules.
- Synthetic: Instances are drawn from a random model or a mathematical construction.
- Imitation: Instances copy the structure and statistics of an existing instance, or the problem has no available source.

| Entry | Problem | Class | Level | Parameters | Variables at the defaults | Agrees with an independent model | Fidelity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [ac-optimal-power-flow-relaxation](ac-optimal-power-flow-relaxation/8fc8b33baa66/README.md) | Semidefinite relaxation of alternating current optimal power flow | Energy and utilities | Scenario | 2 | 5,604 | – | – |
| [bell-inequality-npa-hierarchy](bell-inequality-npa-hierarchy/7d30450669b4/README.md) | Quantum bounds on bipartite Bell inequalities | Engineering and physical sciences | Synthetic | 3 | 7,381 | – | – |
| [binary-image-restoration](binary-image-restoration/99ad568b133a/README.md) | Semidefinite relaxation of binary image restoration | Statistics, finance and machine learning | Synthetic | 3 | 524,800 | – | – |
| [boxqp-shor-rlt](boxqp-shor-rlt/b7433e76a696/README.md) | Shor relaxation of box-constrained quadratic maximization | Mathematical problem classes | Synthetic | 2 | 4,516 | – | – |
| [copositivity-sos-test](copositivity-sos-test/3e1cbd9e0ef9/README.md) | Level-one sum-of-squares test for matrix copositivity | Mathematical problem classes | withdrawn | 2 | – | – | – |
| [frequency-assignment-min-k-partition](frequency-assignment-min-k-partition/4506d0f2573f/README.md) | Semidefinite relaxation of minimum-interference frequency assignment | Network design and telecommunications | Scenario | 2 | 5,582 | – | – |
| [hard-sdp-no-strict-complementarity](hard-sdp-no-strict-complementarity/d41bf0a2c85e/README.md) | Semidefinite programming without strict complementarity | Mathematical problem classes | Synthetic | 2 | 19,306 | – | – |
| [k-means-clustering-relaxation](k-means-clustering-relaxation/4e2372a44ffb/README.md) | Peng–Wei semidefinite relaxation of k-means clustering | Statistics, finance and machine learning | Synthetic | 4 | 3,570 | – | – |
| [liquid-liquid-equilibria-experiment-design](liquid-liquid-equilibria-experiment-design/931b7a390a9a/README.md) | Optimal experimental design for ternary liquid-liquid equilibria | Statistics, finance and machine learning | withdrawn | 3 | 4,774 | – | – |
| [lovasz-theta](lovasz-theta/06783f267173/README.md) | Lovász theta number of a graph | Graph problems | Synthetic | 2 | 30,876 | – | – |
| [max-cut](max-cut/bce7349b8c80/README.md) | Goemans-Williamson semidefinite relaxation of maximum cut | Graph problems | withdrawn | 1 | 106,030 | – | – |
| [maximum-variance-unfolding](maximum-variance-unfolding/e628cfeb1151/README.md) | Maximum variance unfolding | Statistics, finance and machine learning | Synthetic | 2 | 27,028 | – | – |
| [min-bisection](min-bisection/9d2640400e9a/README.md) | Semidefinite relaxation of minimum weight graph bisection | Graph problems | Synthetic | 1 | 73,920 | – | – |
| [mri-b1-shimming-relaxation](mri-b1-shimming-relaxation/cafb9d61f6a9/README.md) | Transmit field shimming in magnetic resonance imaging | Engineering and physical sciences | Scenario | 2 | 466 | – | – |
| [multiload-free-material-optimization](multiload-free-material-optimization/152ec9e0a0cc/README.md) | Free material optimization under two load cases | Engineering and physical sciences | Scenario | 1 | 38,673 | – | – |
| [nearest-correlation-matrix](nearest-correlation-matrix/336d9788acac/README.md) | Weighted nearest correlation matrix | Statistics, finance and machine learning | Scenario | 1 | 6,839 | – | – |
| [nuclear-norm-matrix-recovery](nuclear-norm-matrix-recovery/1e1cb2e191aa/README.md) | Low-rank matrix recovery by nuclear norm minimization | Statistics, finance and machine learning | Synthetic | 4 | 2,346 | – | – |
| [pose-graph-slam-se-sync](pose-graph-slam-se-sync/d6d814f29c28/README.md) | Semidefinite relaxation of three-dimensional pose graph estimation | Engineering and physical sciences | Scenario | 4 | 210,276 | – | – |
| [potts-multiclass-labeling](potts-multiclass-labeling/26eebb5dfa78/README.md) | Semidefinite relaxation of multiclass image labelling with a Potts prior | Statistics, finance and machine learning | Synthetic | 2 | 117,855 | – | – |
| [power-dispatch-moment](power-dispatch-moment/328d0adc2232/README.md) | Lasserre moment relaxation of economic dispatch with quartic costs | Energy and utilities | withdrawn | 2 | – | – | – |
| [quadratic-knapsack-moment-relaxation](quadratic-knapsack-moment-relaxation/06c181d26751/README.md) | Second-order Lasserre moment relaxation of quadratic knapsack | Packing, cutting and knapsack | Imitation | 2 | 4,523 | – | – |
| [quantum-state-discrimination](quantum-state-discrimination/5bac8ba53dc1/README.md) | Minimum-error quantum state discrimination | Engineering and physical sciences | Synthetic | 3 | 8,778 | – | – |
| [rdm-electronic-structure](rdm-electronic-structure/a210e38c36c7/README.md) | Variational two-electron reduced density matrix optimization | Engineering and physical sciences | Scenario | 2 | – | – | – |
| [sensor-network-localization](sensor-network-localization/ababb264942c/README.md) | Semidefinite relaxation of planar sensor network localization | Engineering and physical sciences | Imitation | 6 | 53,098 | – | – |
| [sos-polynomial-lower-bound](sos-polynomial-lower-bound/61cdbcf2bd19/README.md) | Sum-of-squares lower bound for a polynomial | Mathematical problem classes | withdrawn | 3 | 31,880 | – | – |
| [sparse-pca-relaxation](sparse-pca-relaxation/b8154b9eeaca/README.md) | Semidefinite relaxation of sparse principal component analysis | Statistics, finance and machine learning | Synthetic | 2 | 3,136 | – | – |
| [sparse-sos-chained-polynomial](sparse-sos-chained-polynomial/55e0630ee30a/README.md) | Sparse sum of squares relaxation of the chained singular function | Mathematical problem classes | Synthetic | 1 | 54,890 | – | – |
| [stable-set-moment-relaxation](stable-set-moment-relaxation/c4bca6bb4926/README.md) | Order-two Lasserre relaxation of the Motzkin–Straus stable set program | Graph problems | Synthetic | 1 | 5,278 | – | – |
| [truss-topology-design](truss-topology-design/53b4915fda56/README.md) | Minimum-volume truss topology design with a compliance bound | Engineering and physical sciences | withdrawn | 1 | – | – | – |
