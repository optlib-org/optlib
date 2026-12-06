# Nonconvex quadratic optimization (Nonconvex QP)

The Nonconvex QP collection of [OPTLIB](../README.md). Each problem has a nonconvex (indefinite or concave) quadratic
objective under linear constraints, over continuous variables, solved to global optimality. For each seed, a generator
of this collection writes `data.json` (the instance data) and `model.qps` (the model in QPS format: MPS with a QUADOBJ
section that holds the lower triangle of the objective's quadratic matrix).

Each entry is a generator written and validated by the OPTLIB workflow, with its declared parameters, defaults that
give a small instance that is not quick to solve, and a scale that grows every size parameter together; its README
describes the problem, the parameters and the sizes along the scale, and its `citation.json` the paper that states the
model of a problem written from a description.

```bash
python library/generate.py --list
python library/generate.py bimatrix-nash-equilibrium-qp --describe
python library/generate.py bimatrix-nash-equilibrium-qp --scale 4 --seeds 1-20 --out instances/
```

An entry's level says how its instances are made ([levels](../README.md#levels)):

- Scenario: Instances are built from a simulated application, following its rules.
- Synthetic: Instances are drawn from a random model or a mathematical construction.
- Imitation: Instances copy the structure and statistics of an existing instance, or the problem has no available source.

| Entry | Problem | Class | Level | Parameters | Variables at the defaults | Agrees with an independent model | Fidelity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [bimatrix-nash-equilibrium-qp](bimatrix-nash-equilibrium-qp/89d5ff60f554/README.md) | Nash equilibrium in a bimatrix game | Mathematical problem classes | Synthetic | 2 | 20 | – | – |
| [box-constrained-qp](box-constrained-qp/5caff337acdc/README.md) | Box-constrained nonconvex quadratic maximization | Mathematical problem classes | Synthetic | 2 | 44 | – | – |
| [concave-knapsack](concave-knapsack/558ef63a964a/README.md) | Continuous concave quadratic knapsack | Packing, cutting and knapsack | Synthetic | 2 | 256 | – | – |
| [concave-quadratic-minimization](concave-quadratic-minimization/6a330aeb4f92/README.md) | Linearly constrained separable concave quadratic minimization | Mathematical problem classes | Imitation | 3 | 90 | – | – |
| [disjoint-bilinear-program](disjoint-bilinear-program/a583a48c2401/README.md) | Disjoint bilinear programming | Mathematical problem classes | Synthetic | 4 | 68 | – | – |
| [graph-bisection-continuous-qp](graph-bisection-continuous-qp/3998a498551a/README.md) | Minimum-weight graph cut with a prescribed part size | Graph problems | Synthetic | 4 | 586 | – | – |
| [head-dependent-hydropower-scheduling](head-dependent-hydropower-scheduling/acfe1fe1b685/README.md) | Hydropower scheduling with storage-dependent head | Energy and utilities | Synthetic | 2 | 1,512 | – | – |
| [indefinite-qp-known-optimum](indefinite-qp-known-optimum/04f0ff1b7e3d/README.md) | Nonconvex quadratic programming with known global minima | Mathematical problem classes | Synthetic | 4 | 10 | – | – |
| [linear-bilevel-penalty-qp](linear-bilevel-penalty-qp/020c98ba54ab/README.md) | Linear bilevel optimization with a duality gap penalty | Mathematical problem classes | Synthetic | 2 | 22 | – | – |
| [linear-multiplicative-program](linear-multiplicative-program/2221062d3282/README.md) | Two-factor linear multiplicative programming | Mathematical problem classes | Synthetic | 2 | 802 | – | – |
| [standard-quadratic-program](standard-quadratic-program/d25ab86a2b25/README.md) | Standard quadratic programming over the simplex | Mathematical problem classes | Synthetic | 1 | 160 | – | – |
