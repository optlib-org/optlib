# OPTLIB file formats

Each seed's folder holds `data.json`, `instance.json` and one model file. A solution is `solution.json`.

## data.json

One JSON object whose keys are the problem's data fields (`--describe` lists them with their meaning, units and index
order). Indexed data are lists, and sparse data are objects with string keys.

Most instances also contain `feasibility_witness`, a feasible solution built into the instance. It proves that the
instance is feasible and is usually not optimal. In the MILP and QP collections it maps names of variables in the
model file to values; it sets every integer variable and may omit continuous ones. In the SDP collection it is stated
in the problem's own terms. It is not one of the data fields: remove it before giving the data to a method under test.

## instance.json

The problem, the version of its generator, the seed, the scale factor and the parameter values.

## solution.json

One JSON object whose keys are the problem's solution fields (`--describe` lists them). The values are the problem's
decisions, not the model's variables. `python generate.py --check <seed folder> solution.json` prints `Feasible` with
the objective value, or `Infeasible` with up to 20 violated requirements, and exits with status 0 or 1.

## model.mps (MILP)

Free MPS: fields are separated by spaces and names can be longer than eight characters. The file states the
mixed-integer linear program

```text
min or max   cᵀx + c₀
subject to   bᴸ ≤ Ax ≤ bᵁ
             xᴸ ≤ x ≤ xᵁ
             xⱼ ∈ ℤ   for j ∈ J
```

The vector x ∈ ℝⁿ holds the variables, one per column. Inequalities between vectors hold entry by entry, and a bound
can be infinite. After comment lines that start with `*`, the file has the sections NAME, OBJSENSE, ROWS, COLUMNS, RHS,
BOUNDS and ENDATA, with RANGES for constraints bounded on both sides. Rows and columns carry the names of the
generator's model. Each symbol comes from the file as follows:

- OBJSENSE gives the sense, MIN or MAX.
- ROWS names the objective row, of type N, and the m constraint rows, each of type E, L or G.
- COLUMNS lists the nonzero coefficients of each column j: its entry in the objective row is cⱼ, and its entry in row
  i is Aᵢⱼ.
- RHS gives the right-hand side bᵢ of row i, which is 0 when the row has no entry. A row of type E has
  bᴸᵢ = bᵁᵢ = bᵢ, a row of type L has bᴸᵢ = −∞ and bᵁᵢ = bᵢ, and a row of type G has bᴸᵢ = bᵢ and bᵁᵢ = +∞.
- An entry Rᵢ in RANGES gives a row of type L the lower side bᴸᵢ = bᵢ − |Rᵢ| and a row of type G the upper side
  bᵁᵢ = bᵢ + |Rᵢ|.
- The right-hand side of the objective row is −c₀: `RHS Obj -417` adds 417 to the objective. Add it when comparing a
  solver's objective with the checker's.
- A column without an entry in BOUNDS has xᴸⱼ = 0 and xᵁⱼ = +∞. The bound type LO sets xᴸⱼ, UP sets xᵁⱼ and FX sets
  both to one value. MI sets xᴸⱼ = −∞, PL sets xᵁⱼ = +∞ and FR makes the column free.
- The integer columns form the set J and lie between MARKER lines with INTORG and INTEND. A binary column has the
  bound type BV, which puts j in J with xᴸⱼ = 0 and xᵁⱼ = 1.

Reference: https://lpsolve.sourceforge.net/5.5/mps-format.htm

## model.qps (Convex QP, Nonconvex QP, MIQP, QUBO)

QPS extends MPS with a QUADOBJ section after BOUNDS for the quadratic part of the objective. The file states

```text
min or max   ½ xᵀQx + cᵀx + c₀
subject to   bᴸ ≤ Ax ≤ bᵁ
             xᴸ ≤ x ≤ xᵁ
             xⱼ ∈ ℤ   for j ∈ J
```

The matrix Q is symmetric. Each line of QUADOBJ gives one nonzero entry Qᵢⱼ on or below the diagonal as two column
names and a value, and Qⱼᵢ = Qᵢⱼ. The quadratic term is ½ xᵀQx = ½ Σⱼ Qⱼⱼ xⱼ² + Σ_{i>j} Qᵢⱼ xᵢxⱼ, so a diagonal entry
is twice the coefficient of xⱼ², and an off-diagonal entry is the coefficient of xᵢxⱼ.

The other sections follow MPS and give the sense, c, c₀, A, bᴸ, bᵁ, xᴸ, xᵁ and J in the same way; c₀ is the negated
right-hand side of the objective row. Every variable's bounds are written out in BOUNDS. Integer and binary columns lie
between MARKER lines, and a binary column has the bounds 0 and 1.

Q is positive semidefinite in the Convex QP collection and can be indefinite in the others. In the Convex QP and
Nonconvex QP collections every variable is continuous and J is empty. In the MIQP collection J holds the integer and
binary columns. In the QUBO collection every column is binary and the file has no constraint rows.

Reference: Maros and Mészáros (1997), A repository of convex quadratic programming problems, https://doi.org/10.25561/95240

## model.dat-s (SDP)

SDPA sparse format, the format of the SDPLIB test set. The file states the model in SDPA's dual form:

```text
max          ⟨F₀, Y⟩
subject to   ⟨Fᵢ, Y⟩ = cᵢ,   i = 1, …, m
             Y = diag(Y₁, …, Y_K) ⪰ 0
```

Here ⟨A, B⟩ = tr(AᵀB) = Σᵣₛ Aᵣₛ Bᵣₛ. The matrices F₀, …, Fₘ are symmetric and have the same blocks as Y. Y has one
block Yₖ of size nₖ for each matrix variable larger than 1 × 1, in order. When the model has scalar variables, 1 × 1
matrix variables or slacks of inequality constraints, a final block Y_K, which is diagonal, holds them as its diagonal
entries. Its size is written as the negative number −n_K, and Y ⪰ 0 makes these entries nonnegative.

The file opens with two comment lines that start with `"`. The second,
`"objective of the model: <sign> * <F0, Y> + <constant>`, gives the model's objective as σ⟨F₀, Y⟩ + d with the sign σ
and the constant d. The sign is 1 for a maximization. For a minimization it is −1, and F₀ holds the negated objective.
Use this line to convert a solver's SDPA objective into the model's objective. Next come m, the number of blocks K, the
block sizes n₁, …, n_K and the vector c. Each remaining line gives one nonzero entry as matrix number i (0 for F₀),
block k, row, column and value. Only entries on or above the diagonal are listed. Since ⟨Fᵢ, Y⟩ counts an off-diagonal
entry twice, a term α·Xᵣₛ of the model with r ≠ s appears as the entry α/2.

Reference: https://plato.asu.edu/ftp/sdpa_format.txt
