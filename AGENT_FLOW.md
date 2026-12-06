# Executable agent and event flow

The workflow is executed by Python in [`instance_factory/workflow.py`](instance_factory/workflow.py). `python -m instance_factory` enters that module through [`__main__.py`](instance_factory/__main__.py); the installed `instance-factory` command uses the same entry point. The README explains how to run it. The orchestrator does not read or execute the README.

[`instance_factory/flow.json`](instance_factory/flow.json) declares the supported stages, events, inputs, outputs, and transitions. The Python orchestrator implements those transitions. Inspect the contract and a run's recorded progress with:

```bash
python -m instance_factory flow
python -m instance_factory status --run-dir runs/my-run
```

These inspection commands do not call the model API or submit compute jobs. `status` reads saved events and artifacts; the running orchestrator performs live scheduler polling.

## Scope

The main workflow accepts an arbitrary problem description, optional paper/source URLs, a MIPLIB identifier, and data requirements, with no registered family needed. It asks the selected model to recover or construct a task-specific formulation, data schema, and generator. Missing original data are synthesized when the task permits it; inferred model choices are recorded separately from source-supported and user-specified details. The model comes from the provider file, else from the configuration's `model` or `--model`; the shipped configuration names none, and a run whose provider file names no model stops with an error.

The configuration's `collection` names the collection the generator joins, one of those [`library/collections.json`](library/collections.json) defines: `milp` (the default), `convex-qp`, `nonconvex-qp`, `miqp`, `qubo` or `sdp`; `qp` leaves the QP collection to the validated model. The prompts carry the collection's contract (`generic_prompts.use_collection`), and `python -m instance_factory library install RUN` puts an accepted entry into `library/<collection>/` (see [EVALUATION.md](EVALUATION.md#publishing-an-accepted-run)).

A MILP is expressed as explicit linear constraints and objective with binary, integer, and continuous variables, including at least one integer or binary variable. Nonlinear source models are linearized in the specification, with the transformation recorded. Validation solves it with SCIP unless the run names another solver (`--solver`).

A QP has linear constraints and a quadratic objective, which `build_model` sets with `set_nonlinear_objective` from `pyscipopt.recipes.nonlinear` (an epigraph: one unbounded variable and one quadratic constraint); integer variables are optional. The harness reads the objective back from the epigraph (`library/formats.py`, `quadratic_objective`) into the snapshot's `quadratic` list ([name_i, name_j, q], q the coefficient of x_i x_j) and writes each instance as QPS text (MPS with a QUADOBJ section, the objective being c'x + x'Qx/2 + constant) under the name `model.mps`, which SCIP reads back for the roundtrip; the library's `generate.py` writes the same text as `model.qps`. The library holds QPs in four collections whose models share the QP form (`generic_validation.form_of`): `qubo` (binary variables only, no constraint), `miqp` (some integer or binary variable), and over continuous variables `convex-qp` and `nonconvex-qp`, by the curvature of the objective, measured from the eigenvalues of its Hessian block by block over the variables its terms join: a block of up to 2,500 variables decomposed densely, a larger one positive semidefinite by its Gershgorin discs or else its smallest eigenvalue estimated by 150 Lanczos steps (`quadratic_convexity`, `qp_collection`). A run of one of them gets that collection's contract, and its validation fails a default instance of another kind (`CollectionMismatch`); an entry is installed in the collection its validated model measures. Validation solves QPs with COPT (`coptpy` with its license file, which a sandboxed job reaches through the solver broker outside the sandbox) unless the run names another solver. The objective check is off, validation records but does not require nontrivial instances (the defaults search sizes the published defaults), a solution's objective includes its quadratic terms, and an instance without integer variables is tiered by its solve time alone. In the problem check, the checker compares numbers to an absolute and a relative 1e-6, the tolerance to which a solver meets bounds and equations, and a model without integer variables gives every solution the problem's objective up to a relative 1e-4.

An SDP's `build_model` returns its model as plain data instead of a PySCIPOpt model: symmetric matrix variables constrained positive semidefinite, optional bounded scalars, and linear constraints and a linear objective over matrix entries and scalars (`library/formats.py`, `sdp_standard`). [`sdp.py`](instance_factory/sdp.py) checks and canonicalizes it, writes it in SDPA sparse format (`model.dat-s`: maximize <F0, Y> subject to <Fi, Y> = ci, one block per matrix variable of order 2 or more, and a diagonal block for the scalars, the slacks of inequalities and the 1 by 1 matrix variables), reads the file back, solves it with BRISK, an open-source interior-point SDP solver that needs no license (`python -m instance_factory solvers install brisk`), and checks the solution with NumPy by the primal DIMACS errors (constraint violations and negative eigenvalues relative to 1 + ||b||_1, each at most 1e-5) and the objective. A run that names COPT (`--solver copt`) solves its SDPs with COPT's interior-point solver instead, in the solver broker outside the sandbox (`solvers.needs_broker`). The family check, the problem check, the objective check, the feasibility fit and feasibility witnesses do not apply to an SDP, whatever the configuration sets. An instance the solver cannot finish within the solve limit, or whose largest matrix variable has more than 1,500 rows (which it is not given), is a size-limit failure, which a repair answers with smaller size defaults; the SDP contract asks for defaults that take the solver several seconds (a 300-row matrix variable with 3,000 sparse constraints).

“OPTLIB agent” is the role name in the system prompt. Specification, implementation, review, and repair are API calls orchestrated by Python; acceptance always requires the numerical checks of a compute job.

## Control flow

```mermaid
flowchart TD
    START["start: load configuration"] --> MODE{"Command path"}
    MODE -->|run: custom problem| DISCOVER["source_discovery: research plan, cited references, index searches, URLs and linked papers; skills_selected"]
    DISCOVER --> FETCH["fetch_evidence: retrieved text and recorded provenance"]
    FETCH --> SPEC["agent_specification: model and data recipe"]
    SPEC -->|family_check on| FAMILIES["declared_families: variable and constraint families read from the specification"]
    FAMILIES --> CODE
    SPEC --> CODE["agent_implementation: Python generator"]
    MODE -->|run --resume-from| RESUME["resumed_before_review: reuse evidence, specification and latest implementation"]
    MODE -->|generate --generator| REUSE["reuse_generator: verify accepted generator hash and provenance"]
    CODE --> STATIC["static_validation: parse and audit candidate"]
    RESUME --> STATIC
    REUSE --> STATIC
    STATIC -->|passes; API workflow| REVIEW["agent_review: code review, fidelity review and data-recipe review"]
    STATIC -->|approved build_model unchanged| REUSED["review_reused: the code review's approval stands; fidelity and data-recipe reviews when generate_data changed"]
    REUSED --> CROSS
    STATIC -->|passes; generate command| COMPUTE["compute_validation: submit independent checks"]
    REVIEW -->|approved| CROSS["agent_crosscheck: independent build_model versions from the specification and from the task"]
    CROSS --> COMPUTE
    COMPUTE --> SUBMIT["job_submitted: compute job ID (local or Slurm)"]
    SUBMIT --> POLL["job_state: squeue polling"]
    POLL --> ACCOUNT["Collect worker results, sacct, seff"]
    ACCOUNT -->|worker passes and job COMPLETED, exit 0| COMPLETE["complete: accepted generator and summary"]
    COMPLETE --> PUBLISH["publish_started ... published: library entry, data rules, defaults, scale, page"]
    STATIC -->|candidate fails| INVALID["validation_failed: concrete feedback"]
    REVIEW -->|rejected| INVALID
    ACCOUNT -->|validation fails| INVALID
    INVALID --> BUDGET{"Repairable error, API workflow and repairs remain?"}
    BUDGET -->|yes| REPAIR["agent_repair: complete corrected module"]
    ACCOUNT -->|proven infeasible instance or a failing witness of an approved model| DATAFIX["agent_repair: data recipe only; build_model frozen"]
    DATAFIX --> STATIC
    REPAIR --> STATIC
    BUDGET -->|no| FAILED["failed: retain diagnostic artifacts"]
    ACCOUNT -->|inconclusive solve or no incumbent| FAILED
    FETCH -.->|source failure| FAILED
    SPEC -.->|API failure| FAILED
    CODE -.->|API failure| FAILED
    REVIEW -.->|API failure| FAILED
    REPAIR -.->|API failure| FAILED
    COMPUTE -.->|scheduler failure| FAILED
    POLL -.->|wait timeout| FAILED
```

`static_validation`, `agent_review`, and `compute_validation` announce the start of work. A later `validation_failed` or `complete` records its outcome. An accepted candidate is copied to the run root only after all required checks pass.

## Stage inputs, prompts, and outputs

The system prompt, the task contract and the task-specific prompts live in [`generic_prompts.py`](instance_factory/generic_prompts.py). Public documents are evidence and cannot override user requirements or request execution of document text.

| Stage | Executor | Inputs | Main outputs |
| --- | --- | --- | --- |
| Task intake | `problem.py` | Description, optional sources/MIPLIB identifier, data requirements, finite JSON parameters | Normalized `problem.json`; fixed internal `instance: custom`, `family: custom_milp` |
| Discovery | Model API and `discovery.py` | Task, proposed search queries and URLs; the skill catalog for `00_skills` | `discovery.json`, `skills.json` (selected skills), retrieved source registry, public document snapshots and SHA-256 hashes in `evidence/index.json` |
| Reference | `reference.py` | MIPLIB identifier, if any | `reference/<name>.mps.gz` and `reference.json`, used only for the structural fidelity report; never shown to the model |
| Specification | Model API; general `analysis_prompt` | Task, retrieved text, the collection's contract, selected skills | `specification.json`: readiness, variables, objective, constraints, data schema/recipe, `parameter_schema`, provenance basis, classified assumptions and limitations; normalized `parameter_schema.json`. With `family_check` on (the default), variables and constraints are lists of families `{name, indices, type}` and `{name, indices, expression, optional}` and the objective is `{sense, expression}`; each constraint expression states its rows as an equation or inequality, and domains, bounds and integrality belong to the variable families; `families.py` reads them into `families` in `config.json` (event `declared_families`), after one `01_specification_families` fix call when they cannot be read |
| Implementation | Model API; general `coding_prompt` | Specification, task, source evidence and selected skills | Complete module implementing `generate_data(seed, profile)` and `build_model(data)`. With declared families, every variable and row is named by its family: the family name, then its indices joined by underscores (`x_3_7`, `cover_12`) |
| Static validation | `llm.audit_code`, `lint.py` | Candidate Python source | Syntax and import/operation checks, plus precise checks for common run-time errors (undefined names, missing `random.Random` methods, `.size()` on expressions, tuples or integer keys reaching the stored data, tuple indexing of JSON data in `build_model`), and in a new run declared parameters that `generate_data` never reads or never uses and, with declared families, families that no literal name start in an `addVar` or `addCons` call can belong to. On failure the author fixes the reported error in place (up to two `02_static_fix_N_K` calls, event `agent_static_fix`) without using a repair attempt or a compute job |
| Review | Code (in the adversarial stance), fidelity and data-recipe model calls, made concurrently | Candidate, task, specification, retrieved excerpts and optional operator feedback; the fidelity review reads the task, the excerpts and the code, never the specification | `attempt_N/review.json`, approvals, semantic checks, constraint evidence, counterexamples and issues; every generic review must approve, and a review approves exactly when it shows no violation: each issue gives the code lines, what they make, what the task, its sources or the specification require instead, and what comes out different in the data, the model or its solutions (`reviews.shown_issues`). An issue without all four parts, and a reviewer's own verdict, decide nothing: such concerns are kept as `unshown_issues`. The fidelity review (`fidelity_review` in `review.json`) decides whether the model built is the problem the task names: a defining constraint family built for a sample of its members, a constraint or objective term the problem lacks (rows added to reproduce an original instance's counts included), a bound or linearization that cuts off or admits solutions, an objective that is constant or optimized by one fixed solution, a generic matrix in place of the problem's entities, or data that ignore a generation rule of the problem definition rejects the candidate, and its issues are never downgraded. Issues cover the model only; witness, parameter-range and runtime observations go to non-blocking `harness_checked_notes`, which the harness checks exactly and passes to a later compute repair as hints. Issues that quote a harness size limit always become such notes, since the compute job measures the size and fits the size defaults; a rejection left with only witness issues, or none, is turned into an approval (`downgraded_issues`). An approved `build_model` is frozen for data-side failures, and while it is unchanged the code review's approval is reused (`review_reused`, `reused_from_attempt` in `review.json`) instead of being reviewed again; the fidelity review reads the code again whenever `generate_data` changed since the last version it approved. The data-recipe review (`attempt_N/recipe_review.json`) reads the specification's data recipe and the data part of the code, and runs whenever `generate_data` or what it uses changed since the last version it approved: a step the code skips or replaces with a simpler structure rejects the candidate |
| Crosscheck | Model API (optionally a separate reviewer provider), concurrently with the reviews and the compute job | The specification (first version) or the task and source excerpts (second version, gate mode), with the `generate_data` source and `DATA_FIELDS` only | `attempt_N/independent_build_model.py` and, in gate mode, `independent_build_model_2.py`; compared numerically in compute validation |
| Adjudication | Model API (the reviewer provider), after compute validation | The task, source excerpts, the candidate `build_model`, the data recipe with `DATA_FIELDS`, and the independent versions with their optima | `attempt_N/adjudication.json`: each modeling difference and which reading the task supports; corrections that amend the specification when the candidate must change |
| Compute validation | Compute backend (`compute.py`: local or Slurm), `generic_worker.py`, `generic_validation.py`, `features.py` | Candidate, parameters, seeds and independently written numerical checker | MPS, data, solution, model structure, features, difficulty, manifests, and `attempt_N/results.json` with usefulness, diversity, fidelity, profile checks and crosscheck. When the candidate proves an instance infeasible and its witness fails, the independent versions are solved on the same data and `fault` names the side at fault: `model` when one of them finds it feasible, `data` when all prove it infeasible. With declared families, the default-profile models are checked against them before any solve: the objective sense, at least one variable of every variable family with its declared type, and at least one row of every constraint family not marked optional; a model name belongs to the longest declared family it starts with. A mismatch fails the candidate with `FamilyMismatch` and the missing families (`families` in `results.json`) |
| Repair | Model API; prompt in `workflow.py` | Failed candidate, task/contract and repairable validation feedback; after a size-limit failure, the size parameters with defaults and ranges | Complete replacement module and explanation of fixes; optionally `parameter_defaults` (smaller size defaults, applied to `parameter_schema.json`, event `parameter_defaults`), and after easy instances or a size floor above the original, an amended `data_recipe` (event `data_recipe_amended`, reason `trivial` or `size_floor`); after a review rejection that shows the specification itself contradicting the task, the definition or a source, `specification_changes` correcting its `objective`, `constraints`, `boundary_conditions` or `data_recipe` (events `specification_amended` and `data_recipe_amended`, reason `source_conflict`), which the reviews read from then on |
| Acceptance | Python orchestrator | Passing worker report and every compute task exiting with code 0 | Root `generator.py`, `summary.json`, `final_recipe.json`, hash, accepted attempt and job ID |
| Publishing | Python orchestrator (`publish.py`); compute jobs for the defaults' builds and solves and the scale | The accepted run, its evidence, and the original instance's statistics when the task names one | `publish/library/<collection>/<family>/<version>` with data rules, level, typeset formulation, defaults, scale, size formula and reference; `publish/site/` with the page record and the generator folder; `publish/report.json`. `library install RUN` copies the entry into the library. See [EVALUATION.md](EVALUATION.md#publishing-an-accepted-run) |

Model requests and parsed responses are saved under `agent_trace/`. Custom calls include `00_discovery` and `00_skills`, followed by `01_definition` (`01_definition_N` for later answers), `01_specification` (`01_specification_constructed` after a `ready: false` answer when synthetic data are permitted, and `01_specification_families` when its families cannot be read), `02_implementation`, `03_review_N`, `03_fidelity_N`, `03_recipe_N`, `03_crosscheck_N`, `03_checker_N`, `03_objective_<property>`, `03_adjudication_N`, `03_problem_adjudication_N` and `04_repair_N`. A `_compact` suffix marks a retry after truncated output. When the provider profile has a `thinking` option (a Chat Completions endpoint with a thinking switch) or an `effort`, the `02_implementation` and `04_repair_N` calls ask the model to reason before it answers (`"thinking": "off"` in the configuration turns this off; `"thinking": "code"` requires it, and the value used is recorded in `config.json`); their output limit is 65,536 tokens for the reasoning and the answer together, and the reasoning is saved as `reasoning` in the response trace. The code review looks, in the adversarial stance, for missing constraints, boundary-condition errors and semantic counterexamples; the fidelity review decides whether the model is the named problem; and the data-recipe review checks generate_data against the specification's data recipe. Each approves exactly when it shows no violation. They use the configured model provider and do not constitute an independently trusted domain proof. Credentials are read separately and are not included in trace artifacts.

The AST audit restricts generated imports, I/O, dynamic execution, and solver calls inside the generator, and rejects in-place updates (`+=`, `-=`, `*=`) of names that alias a model variable or stored expression inside `build_model`. In addition, compute jobs run the worker under `unshare` without network access, with `/home` and local credential files masked and a file-size limit (`--sandbox none` disables this). The worker controls when to generate, export, and solve the model.

## Source discovery and evidence

Discovery looks for the documents that define the task's problem. The `00_discovery` call proposes up to three searches (the exact title of a publication that defines the problem with its first author's surname, or the application and its decisions in a few words, and one for the paper or benchmark library that generates its test instances) and up to three addresses it knows exactly. A round of discovery then fetches, in order: the sources the task names (its MIPLIB instance page, its source URLs and the URLs in its description), the open copies of the publications the instance page cites, the papers the fetched pages link to, the proposed URLs, and the open copies the searches find.

[`instance_factory/retrieval.py`](instance_factory/retrieval.py) asks five public indexes: OpenAlex, Semantic Scholar, arXiv, Optimization Online and ZIB-Opus (the Zuse Institute Berlin's reports, where many MIPLIB instances are described). When the model connection names a web search in the provider's API (`search_endpoint` and `search_query_limit`, validated in [`instance_factory/providers.py`](instance_factory/providers.py)), every search also goes to it, under the connection's own key, so discovery needs no other key: a title search asks for the exact title as a phrase and keeps the pages with that title, and a free search keeps the results whose title and snippet share its words (a result's title can be a passage of the page); a page's anchor is dropped from its address. A HAL record page or an arXiv abstract or HTML page is read at its full text's address (`/document`, `/pdf/`). A search returns the matching works and the addresses of their open copies, PDFs first, at most four per search; a free search keeps only the works whose titles share at least two of its words and a third of them, since an index also returns works that mention the words anywhere. Each BibTeX entry in an instance page's Reference block (at most three) becomes a search for its exact title, which keeps only the works with that title. A DOI is resolved to the open copies OpenAlex and Semantic Scholar record, which are fetched before the publisher's page. An index that refuses a request under load is asked again after three and then six seconds; an index that fails is recorded and the others answer.

Every source the task names is fetched. Of the documents the workflow finds itself, it attempts at most ten and keeps at most five full documents per round: a PDF, or a web page of at least 15,000 characters that names no other full text. An abstract or landing page costs an attempt and stays as evidence; the full text a landing page declares (`citation_pdf_url`) is fetched next. Links in navigation, headers and footers are not followed, and a free search's hits are skipped once the round has retrieved a PDF. Public fetches have redirect, byte (10 MB), time, PDF page (120) and prompt-context limits. Requests carry a generic client name and no personal detail.

Only fetched and extracted text becomes evidence. `discovery.json` records the research plan, the cited references with their candidates, every search with the works it returned, the DOIs resolved to open copies, failures and `grounding_status`. With no retrieved text, that status is `user_description_only` and the specification labels inferred model details. The runtime rejects specification citations that do not match retrieved URLs. When the task permits synthetic data, a `ready: false` answer is followed by one `01_specification_constructed` call that asks for the specification constructed from the task description and the retrieved text, with constructed parts marked `inferred_model`; a `ready: false` specification after that stops with its missing requirements.

### Retrieval skills

[`instance_factory/retrieval_skills/`](instance_factory/retrieval_skills/) holds the know-how the `00_discovery` and `01_definition` calls use to propose searches and addresses: `finding-sources` (what defines a problem, where defining papers, competition specifications and benchmark documentation are published, how to search for a known title or an unknown application, where the generation of test instances is stated, never composing a DOI or an identifier) and `miplib-instances` (how the problem behind a MIPLIB instance is traced to its source). Each file has a `name`, a `description` and `applies` (`always`, or `miplib` for a task that names a MIPLIB instance); every skill that applies goes into both prompts.

## Problem-class skills

[`instance_factory/skills/`](instance_factory/skills/) holds one Markdown file per problem class: production planning, set covering and partitioning, machine and project scheduling, timetabling and rostering, network flow and design, facility location, knapsack and packing, and unit commitment. Each file has a `name` and a `description` of the problems it covers, then standard formulations with their strong forms, data recipes that keep instances hard, ways to plant a feasible solution and common mistakes. No skill names a benchmark instance.

After discovery, the `00_skills` call receives the task and the catalog (name and description of every skill). It first names the problem the task describes (`problem`), then returns `skills`: at most two names whose description covers that problem, closest first, or none. Unknown names are dropped. `skills.json` records the answer and the selection, and the event `skills_selected` reports it. The bodies of the selected skills go into the `01_specification`, `02_implementation` and `04_repair_N` prompts, after the contract, with the instruction that the task, its sources and the contract take precedence. The reviews and the crosscheck never receive them. A resumed run reuses the earlier selection. `"skills": "off"` in the configuration skips the `00_skills` call and no skill text reaches any prompt.
## What general validation checks

The compute job runs the harness self-test (the full suite once per code and environment fingerprint, then a quick check) and starts the worker (through `srun` on Slurm). Independently written code checks:

1. Plain finite JSON data, reproducible generation, and reproducible model construction for the same seed/profile.
2. The collection's model form (see [Scope](#scope)), supported variable types, finite supported coefficients, and model-size limits.
3. Distinct mathematical matrices across configured seeds.
4. Export/reload agreement of the model file (MPS, QPS or SDPA) for the mathematical structure.
5. Incumbent variable bounds, integrality, every linear row, and objective value, evaluated outside the generated model code.
6. A passing worker result and every compute task exiting with code 0.
7. The same checks for a reduced `small` profile when the schema declares size parameters.
8. Agreement with independently written `build_model` versions on the small-profile data when they are solved to optimality. Gate mode requests two versions and accepts the candidate when its optimum matches either, so one faulty independent author cannot reject a correct candidate (`--crosscheck report` records without gating). See [Crosscheck and adjudication](#crosscheck-and-adjudication).
9. An objective that ranks solutions: the crosscheck instance is solved again in the opposite objective direction (20 s); an objective that reaches the same value both ways is constant on the feasible set, and the point with every variable at its bound nearest zero is checked too: when it is feasible and optimal, one fixed solution solves the instance whatever its data; both are decided on the LP relaxation, which contains every integer solution, so they need no proven optimum and an integer optimum that happens to meet a bound on one instance does not count (`objective_check` in `results.json`, status `constant` or `trivial_solution`). The orchestrator asks once per run and property whether the task's problem makes it so by definition (`03_objective_<property>`, event `objective_question`): a puzzle or a pure feasibility problem gives every solution the same value. When it does, the candidate is accepted with a note; when it does not, the candidate fails and is no fallback, and the run fails if no repair removes the property. A model without objective terms is a feasibility problem and passes. Generating from an accepted generator skips the check.
10. Recorded, not gating by default: instance features, difficulty tiers, batch usefulness and diversity, and structural fidelity to the original MIPLIB instance. `--usefulness-policy require_nontrivial` makes usefulness a requirement: a mostly trivial batch gets a repair of the data recipe alone, from the solve times, nodes, presolve reductions and LP relaxation gaps measured. See [EVALUATION.md](EVALUATION.md).

A generated `data.feasibility_witness`, when present, maps model variable names to
numeric values. The prompt asks for every binary and integer variable; continuous
auxiliary variables may be omitted. Before solving, the worker checks the bounds and
integrality of the given values, every row they fully determine, and every row that no
values of the omitted variables (within their bounds) could satisfy. SCIP then fixes the
given values and searches for a completion of the omitted variables; the completed
solution is checked again row by row. If the given continuous values violate rows but the
integer values are valid, SCIP recomputes the continuous values with the integer values fixed;
the original violations are kept as a warning. Nested values (`{"x": [[1, 0]]}`) are read as
`x_0_0`, `x_0_1`. An invalid or uncompletable witness goes to repair together with the solver's verdict on
the instance; if the witness repair (one per run, `witness_repairs`) cannot fix it, instances certified by checked solver incumbents are accepted and
flagged `witness_invalid` (default `--witness-policy prefer`; `require` rejects them). For an
uncompletable one, an elastic model names the rows the given values force to break. The witness
feedback opens with a summary over every row of the instance (`witness_check.violation_patterns`):
violated rows per constraint family, whether they share a form (activity exactly the negative of the
bound, a common factor, or zero activity), whether the whole family or only a few rows fail, and the
families of variables outside their bounds or fractional. Up to five violated rows per family follow,
with each term's coefficient, value and contribution. An absent
witness is recorded as `not_provided`. The prompt contract
requires this field when claiming feasibility by construction, built from the same data entries and sign
conventions as `build_model`, and asks `generate_data` to derive its data from the planted solution
instead of sampling that can fail on an unlucky seed. Each manifest records `feasibility` with its
basis (`witness`, `incumbent`). A valid witness also certifies an instance for which SCIP finds
no incumbent within the time limit; it is then accepted with difficulty tier `unsolved`. See
[EVALUATION.md](EVALUATION.md#feasibility).

The output reports `validation.scope: "structural_and_numerical"`, `domain_validation: "not_available"`, and `source_alignment: "agent_reviewed"`. A time-limited solve with a checked incumbent passes, with its status and gap recorded. A solve without an incumbent fails the candidate and leaves the model's constraints unchanged.

Operator feedback on the application (for example an omitted requirement) goes into a fresh run with `--review-feedback-file`; the original run and its numerical evidence stay unchanged.

## Crosscheck and adjudication

In gate mode two independent authors write `build_model` while the reviews run. The first reads the specification. The second reads the task and the retrieved source excerpts instead, so a specification that misreads the task cannot mislead both. Both see `generate_data` and `DATA_FIELDS` for the data format, never the candidate's `build_model`. `crosscheck.json` records for each version its `basis` (`specification` or `task`) and whether it `matches` the candidate optimum.

Every generator defines `DATA_FIELDS`, a literal dict stating what each data value is: its meaning in the task, units and index order. Independent authors, the adjudication and library users read the data through it. The compute job records in `data_fields` which data keys it describes.

When the version written from the task disagrees while the one written from the specification agrees, or when every version disagrees, the reviewer adjudicates (`03_adjudication_N`). It lists every modeling difference that can change the optimum (a constraint, a bound, an objective term, a variable domain or the reading of a data field) and decides from the task and its sources which reading each supports: the candidate's, the independent version's, or either. It never sees the specification, so the ruling rests on the task and its sources alone. The ruling is saved as `attempt_N/adjudication.json`.

- **The candidate must change** (some difference supports the independent reading): the repair changes the model at those points only, and the ruling's corrections amend `specification.json`, which the repair, the reviews and the next independent versions read. When only the version written from the task disagreed, the candidate is kept and accepted if later repairs fail.
- **The candidate is upheld:** with an agreeing version it is accepted, and `summary.json` records the adjudication. When every version disagreed, its `build_model` is frozen, and the repair changes only the data recipe and `DATA_FIELDS`, stating precisely the fields the independent versions misread.

The repair never copies an independent version. Without a ruling (no repair left, or a failed call), the repair sees the independent versions labelled by basis and decides from the task and its sources.

## Problem definition

A problem is defined before any model, from the retrieved source that states it: a publication, a regulation or a data
set's documentation (`01_definition`, `problem_definition.json`). A MIPLIB instance page is a reference for size and
structure, never the definition; a task that names no MIPLIB instance may be defined by its own description. The
definition lists the problem's primitive data (its entities and their numbers), what a solution decides, every
requirement a solution meets and the objective, and quotes each requirement and the objective word for word from that
source. It names that source's citation (title, authors, year) and its relation to the instance: `cited` (the
publication MIPLIB cites for the instance, on its instance page or in the MIPLIB paper that introduced it), `same_authors` (a publication by the cited publication's authors on
the same application), `submitter` (the instance submitter's own description or model), `problem_class` (a definition
of the problem class the instance belongs to), `other`, or `task` for a task defined by its own description. The
harness settles the relation from the BibTeX references on the instance page, when it cites anything: a source whose title matches a cited
reference is `cited`, one whose authors wrote a cited publication is `same_authors` (a submitter's own description stays
`submitter`), and one the references bear out neither way, answered as `cited` or `same_authors`, is `other`, as is a relation outside the list; a page
that cites nothing leaves the relation as answered, since a MIPLIB paper may cite the source instead. The library entry records the source, its
citation and its relation (`metadata.json` `definition`), and its page and README name them under "Defined by", with the
source first among the entry's sources. Domains of the decisions (binary, integer, nonnegative) belong to the solution
fields and need no quote. The
harness checks the source and the quotes: a quote must hold at least 20 letters and digits and appear in the source's
extracted text (passages joined by an ellipsis appear in their order, each of at least 10 letters and digits; a shorter passage of at least 8, such as a formula with its number, counts where it occurs exactly once), compared by letters and digits alone, ligatures unfolded and page breaks (the page marker and a page
number beside it) dropped, since text extracted from a PDF splits, joins and hyphenates words and loses symbols. A
sentence that runs across a page also matches without the short line before or after the break (a running footer or
header). Data rules quote their sources the same way. A requirement
or the objective that only another retrieved document states is quoted from that document, whose URL it names as its
`source`; a MIPLIB instance page is never one. When an answer leaves that out, the harness finds the retrieved document
that holds the quote and names it. It asks again with what it found, naming the items whose quotes stand so that they are kept, up to five answers on the same
evidence. An answer that finds no retrieved source defining the problem names the searches and addresses that
would find one (`search`: exact titles with their first author's surname, such as a publication the retrieved sources
cite, and addresses it knows exactly); a source it names that was not retrieved counts as one. They run once as a
second discovery round that keeps the evidence (`discovery.json` `followups`, event `source_followup`), and the problem
is defined again from all the evidence; the call names continue (`01_definition_1`, ...). When that round retrieves
nothing, or its evidence does not define the problem either, the run ends before any model is written (event
`problem_undefined`), so no problem is invented. The specification, the generator,
the reviews, the independent versions, the problem checker and every repair read the definition; the generator's
`DATA_FIELDS` describe every data field it lists, and its `SOLUTION_FIELDS` list exactly its solution fields (a static
check). A resumed run and a library entry keep it.

The definition lists the composite objects the model takes as input (`objects`), such as the candidate crew pairings
that are the columns of a set partitioning model: the data field that holds them, the primitive objects they are made
of (flights), which the data then hold with the attributes the conditions refer to (airports, times), and the
conditions every object of the kind meets, each quoted like a requirement (a pairing's flights connect in place and
time and it returns to its crew base). It lists primitive objects too when the sources state their conditions (a flight
leg arrives after it departs), with no objects they are made of. A condition the sources do not bear out is left out,
and an object without one.
The specification builds every such object from the objects it is made of, and the problem check tests each one.
The data hold a pool of them, as a pairing or route generator makes one. For each primitive object, the pool holds a
number of the legal objects that contain it, drawn at random; that number is a difficulty parameter. A planted solution
that guarantees feasibility is made of legal objects no cheaper than the pool's alternatives, such as each aircraft trip
as a pairing of its own. The application behind the problem is simulated with the structure real instances have, such as
connection banks at hubs, aircraft rotations and overnight stops at outstations.

The definition also lists how its sources generate the problem's data (`generation`): each rule names the data fields
it generates, states the rule (a distribution or range, the structure of a graph or network, or a relation between
fields such as a capacity as a share of the total weight) and quotes it, from the computational experiments of the
papers or a benchmark library's documentation, with the URL of the document that states it when that is not the main
source. The harness checks a rule's fields against the definition's data fields and its quote like a requirement's. A
rule that still fails after the answers is left out (event `generation_rules_left_out`) and the problem stays defined.
The specification's data recipe follows every rule exactly, with its quote as the basis; the fidelity review rejects
data that ignore one; and the data rules of a published entry take a field generated by one as basis `source`, with
that rule's quote.

## Problem check

A crosscheck compares optima on data the candidate generated, so an error encoded in the data (constraint lists in
place of the problem's inputs, say) can pass it. The problem check tests the model against the problem's definition
instead. Every generator returns the problem's primitive inputs only, its entities and their numbers, and derives every
constraint from them; it defines `SOLUTION_FIELDS`, a literal dict stating what a solution of the problem holds (its
decisions in the task's terms), and two functions: `solution_from_model(data, values)` reads a model solution as a
solution of the problem, and `model_from_solution(data, solution)` writes a solution into the model's variables.

While the reviews run, an independent author writes a checker of the problem's solutions (`03_checker_N`,
`attempt_N/problem_checker.py`) from the task, the source excerpts, `generate_data`, `DATA_FIELDS` and
`SOLUTION_FIELDS`, never from the model: `check_solution` lists every requirement a solution violates,
`solution_objective` computes the problem's objective, and `random_solutions` builds feasible solutions from the
problem's definition. The checker is reused while the data and solution formats stay the same. On the crosscheck data
the compute job tests these things (`problem_check` in `results.json`, `problem_check.json`):

1. When the problem definition lists composite objects, the checker's `check_objects(data)` finds every one of them
   meeting its conditions, checked from the data of the objects it is made of; an object whose data lack what a
   condition refers to breaks it (`objects` in the result; finding `objects_violate_definition`).
2. The model's incumbent, read as a solution, satisfies every requirement the checker tests.
3. Each solution the checker builds is feasible in the model, with the variables `model_from_solution` gives fixed and
   the rest completed by the solver.
4. The model's objective gives every such solution the problem's value up to one constant, with the sign the two
   senses imply.

A failing solution is the finding: a concrete counterexample. In gate mode (the default wherever independent
versions run; `"problem_check"` in the configuration sets `gate`, `report` or `off`) the reviewer adjudicates it from
the task and its sources (`03_problem_adjudication_N`, `attempt_N/problem_adjudication.json`). When the candidate
must change, the repair receives the counterexample and the ruling. When the checker misreads the problem, a new
checker written under the ruling tests the same candidate, whose reviews stand (event `problem_recheck`); so does a
checker that could not run or built no solution of the problem, twice per run at most, with the candidate kept as
the fallback. An error in the
candidate's own solution functions goes to the repair. The accepted run keeps its checker as `problem_checker.py`.

## Events and artifact locations

Every event is one JSON object per line, with `schema_version`, a unique `event_id`, an ISO 8601 `time_utc`, a `stage`, a `scope`, and stage-specific fields. The runtime rejects undeclared event names and missing required fields using [`flow.json`](instance_factory/flow.json). Events are also printed to standard output. The `status` command can read older logs without the new envelope and reports incomplete lines or artifacts as warnings.

| Event | File scope | Meaning and relevant fields |
| --- | --- | --- |
| `start` | Run | Configuration loaded; `instance`, `action` |
| `source_discovery` | Run | Starting custom-task research planning and bounded source discovery |
| `skills_selected` | Run | Problem-class skills the `00_skills` call chose; `skills` (names, possibly empty) |
| `fetch_evidence` | Run | Starting source retrieval and evidence processing |
| `agent_specification` | Run | Starting specification call; `agent`, `model` |
| `agent_implementation` | Run | Starting implementation call |
| `resumed_before_review` | Run | Reusing prior evidence/specification/implementation; `previous_run` |
| `reuse_generator` | Run | Reusing an accepted generator without API calls |
| `static_validation` | Run | Auditing candidate; `attempt` |
| `agent_review` | Run | Starting model review; `attempt` |
| `problem_definition`, `source_followup`, `generation_rules_left_out`, `problem_undefined` | Run | Defining the problem from its source; the follow-up round the definition asks for (`queries`, `candidate_urls`, `retrieved` documents); the generation rules left out because their sources do not bear them out (`count`); the run ends without a model when no retrieved source defines it (`reason`) |
| `problem_checker` | Run | The independent checker of the problem's solutions is written or reused; `attempt`, `reused` |
| `problem_check_adjudication`, `problem_check_adjudicated` | Run | Requesting the adjudication of a disagreement with the checker, then its ruling; `attempt`, then `must_change` |
| `problem_recheck` | Run | A new checker tests the same candidate; `attempt` |
| `objective_question` | Run | The task's problem was asked whether it makes a measured objective property so by definition; `property` (`constant`, `trivial_solution`), `allowed` |
| `compute_validation` | Run | Starting submission and compute checks; `attempt` |
| `job_submitted` | Attempt | Submission succeeded; `job_id` |
| `job_state` | Attempt | Queue state changed, heartbeat elapsed, or final accounting arrived; `job_id`, `state`; accounting also includes `exit_code` and `source` |
| `validation_failed` | Run | Candidate failed a required check; `attempt` and relative `failure_file` |
| `agent_repair` | Run | Requesting the next candidate; `attempt` |
| `data_recipe_amended`, `specification_amended` | Run | A repair corrected the specification: its data recipe (`reason`: `trivial`, `size_floor` or `source_conflict`), or the model keys a review showed contradicting the sources (`keys`); `attempt` |
| `fetch_reference` | Run | MIPLIB reference download for fidelity; `instance`, `status` |
| `agent_crosscheck` | Run | Requesting the independent `build_model` versions (written while the reviews run); `attempt` |
| `crosscheck_adjudication`, `crosscheck_adjudicated` | Run | Requesting the adjudication of a crosscheck disagreement, then its ruling; `attempt`, then `must_change` and `differences` |
| `calibrate_generator`, `calibration_complete` | Run | Difficulty calibration of an accepted generator; `parameter`, then `job_id`, `status` |
| `label_instances`, `labels_complete` | Run | Multi-solver labels; `source_run`, `instances`, then `job_id`, `labeled` |
| `complete` | Run | Candidate accepted; `accepted_attempt`, `job_id` |
| `publish_started` | Run | Publishing the accepted generator; `steps` |
| `publish_step` | Run | One publish step finished; `step`, `status` (`done`, `skipped`, `failed`), `detail` |
| `published` | Run | Publishing finished; `entry` (its folder in the run), `failed` (the steps that failed) |
| `failed` | Run | Workflow terminated; `error` |

Run events live in `<run-dir>/events.jsonl`. Job events live in `<run-dir>/attempt_N/events.jsonl`, because each candidate has its own compute job. Reading only the root event file misses job polling. The `status` command combines the saved run and attempt information.

```text
<run-dir>/
  config.json
  problem.json                # custom task
  events.jsonl
  discovery.json              # custom source retrieval report
  review_feedback.json        # optional operator-provided semantic feedback
  source_registry.json
  evidence/index.json
  specification.json
  parameter_schema.json       # declared parameters, ranges and roles
  reference.json              # MIPLIB-seeded tasks; reference/<name>.mps.gz
  agent_trace/                 # API workflow only
  upstream_agent_trace/        # resumed workflow only
  reuse.json                  # generator reuse only
  resumed_from.json            # resumed workflow only
  attempt_0/
    generator.py
    review.json               # API review only
    independent_build_model.py  # crosscheck implementation
    failure.json              # candidate failure, if any
    sandbox.sh                # compute isolation wrapper
    job.sh                    # job script (any backend; Slurm header when submitted with sbatch)
    job.json                  # backend and job ID
    status/task_<N>.json      # written by each task when it exits: exit code, start, end, host
    accounting.txt            # one row per task, same format for every backend
    local_tasks.json          # local backend: process groups, for cancellation
    events.jsonl              # job events
    logs/
    sacct.txt, seff.txt       # Slurm backend only
    instances/seed_<seed>/
      data.json
      model.mps
      solution.json
      manifest.json
      model_structure.json    # generic worker's extracted matrix record
    profiles/small/seed_<seed>/ # reduced-profile check
    crosscheck.json
    chunks/chunk_<k>/results.json  # array batches above eight seeds
    results.json
  attempt_1/                  # created only if repair is attempted
  attempt_2/
  generator.py                # accepted candidate only
  summary.json                # successful acceptance only
  final_recipe.json           # accepted custom generator recipe and provenance
  review.json                 # accepted model review, copied for inspection/export
```

Artifacts are created as their stages execute. API downloads expose an allowlist of accepted artifacts and selected task/discovery/source provenance; raw paper snapshots, API traces, and private credential snapshots are excluded. `data.json` and `solution.json` downloads retain their original bytes and arbitrary field names.

## Retry, failure, and scheduler rules

The shipped configuration sets `max_repairs` to **4**: at most five candidates in all. Each repair builds on the candidate before it, sees the earlier attempts' failures and what their repairs changed, and keeps those fixes. When the worker reports exactly the error an earlier attempt reported, the repair is told which attempts failed that way and which fixes left it unchanged (`"repeat_hint": "off"` turns this off). A candidate that passes every check except its planted witness is kept, and one repair (`witness_repairs`, default 1) fixes the witness; when that repair's candidate fails, the kept candidate is accepted. After a size-limit failure the worker measures the largest scale of the size defaults that fits; the orchestrator lowers the defaults to it and validates the same candidate again without a repair. Without a fit, the size repair may lower the default sizes. In the same way, when SCIP proves an instance infeasible and no fault diagnosis names the model, the worker tries each declared difficulty parameter at the ends of its range, and halfway back from the first end that works, until every seed has a checked solution (`feasibility_fit` in `results.json`); the orchestrator moves that one default and validates the same candidate again in `attempt_N/loosened`. When no value works, the feedback says so and a data repair follows. `"feasibility_fit": "off"` in the configuration turns this off. For a MIPLIB task, when the default model of a passing candidate has fewer than a tenth or more than ten times the original instance's variables, the worker measures how each size parameter moves the variable and constraint counts and searches along the direction that moves all of them toward the original instance's counts (`reference_fit`); the orchestrator moves the defaults there, widening a declared range when it must, and validates the same candidate again in `attempt_N/rescaled`. When that validation fails, the candidate is accepted at its own defaults. A candidate that passes every check but has variables with an objective coefficient in no constraint with another variable (at least 1% of its variables) is kept, and one repair per run links them; when that repair fails, the kept candidate is accepted. Every replacement returns through static validation, both generic reviews, and compute validation. The `generate` command makes no API calls and performs one candidate attempt with no automatic repair.

The API client separately retries selected transient HTTP/network errors and invalid JSON, up to three request attempts. Text around the JSON object and raw newlines or tabs inside its strings are accepted; an answer that still cannot be parsed is saved as `agent_trace/<stage>.invalid_json.json` before the request is repeated. Those retries do not consume the generator repair budget. A truncated answer is saved as `agent_trace/<stage>.truncated.json` with its head, tail and the top-level fields it completed. When those include `python_code` (the model finished the module and kept writing in `fixes` or `notes`), the answer is used with the fields it completed. Otherwise the request is repeated once with a compactness instruction; API exhaustion or a second truncation without complete code terminates the workflow as an API failure.

When SCIP proves a generated instance infeasible, the worker returns `repairable: "data_only"`. The next repair may change only the data recipe: `build_model` and every function and constant it references are compared by syntax tree, and the harness puts the frozen definitions back over any change (missing imports included) without a model call. A model the reviews approved is frozen the same way when its candidate's planted solution fails without a fault diagnosis naming the model, and its approval is reused while it stays unchanged. A failure that points at the model lifts the freeze and the approval: a review rejection, a crosscheck disagreement, a declared family the model misses, variables in no constraint, a constant objective or one optimized by the zero point, a size limit the measured fit could not resolve, or a fault diagnosis naming the model. A crosscheck disagreement the adjudication upheld freezes the model instead (see [Crosscheck and adjudication](#crosscheck-and-adjudication)). Candidate syntax/audit errors, review rejection, and repairable worker failures provide concrete repair feedback. Generic worker outcomes marked `repairable: false`, including an inconclusive solve without an incumbent, stop without asking the model to change the formulation. When a candidate is kept and a later attempt cannot be validated at all (the scheduler, the file system or a review call fails) or its repair call fails, the kept candidate is accepted. The recorded failure is retained for inspection.

Each candidate runs as a compute job on the configured backend (`instance_factory/compute.py`): local processes under a machine-wide CPU cap, or Slurm. The job script is the same for both; it requests `resources` (CPUs, memory, time limit) and, whatever happens, writes `status/task_N.json` with the exit code when it exits. The orchestrator reads completion and success from those status files. With Slurm it runs `sbatch --test-only`, submits with `sbatch --parsable` (both, and `sacct`, are repeated after a transient controller error such as a socket timeout; before a submission is repeated, the queue is searched for a job already started in the attempt directory), polls `squeue` only while status files are missing (every 3 s, then 10 s) and emits state changes or a heartbeat at roughly 45 seconds; a job that leaves the queue without a status file is resolved through `sacct` (for example `TIMEOUT`). Local tasks run in their own process groups; their IDs are recorded in `local_tasks.json` so a cancellation can stop them.

The compute job of a candidate is submitted together with its reviews and independent versions, so the queue wait and the solves overlap the model calls. The job starts with crosscheck settings marked `pending`; the orchestrator writes `crosscheck_modules.json` into the attempt directory once the independent versions exist, and the worker reads it when it reaches the crosscheck. A rejected review, or any error before the job's result is used, writes the `cancel_requested` marker: a job not yet submitted is never submitted, a Slurm job is cancelled with `scancel`, and local tasks are stopped. When the job finished first, the rejection passed to the repair also names its failure, or, when it passed, the variables with an objective coefficient that appear in no constraint.

Acceptance requires both a successful worker report and every task exiting with code 0. `accounting.txt` records each task in one format for all backends (Slurm runs also keep `sacct.txt` and `seff.txt`). A workflow wait timeout does not cancel a submitted Slurm job; inspect the saved `job.json` and scheduler state before taking further action.

## Three execution paths

Run commands from the repository with the environment activated, as described in the [README](README.md). Use a fresh run directory for each command. Computational work runs on the configured compute backend (local CPUs or Slurm); the orchestrating process handles evidence, API calls, and job monitoring. The model provider comes from the `OPTLIB_` environment variables that [`.env.example`](.env.example) lists, or from the provider file `--credentials` names ([PRODUCT.md](PRODUCT.md#the-default-provider)).

**Build a generator for a new task:** discover sources, specify the model/data, implement, review, validate, and repair eligible errors.

```bash
python -m instance_factory run \
  --config configs/default.json \
  --problem-file configs/custom-problem.example.json \
  --run-dir runs/source-run
```

`--config` supplies execution settings (default [`configs/default.json`](configs/default.json)); `--problem-file` supplies the task. Alternatively, provide `--description`, `--miplib-instance`, repeated `--source-url`, and `--data-requirements`. A source URL or MIPLIB identifier alone can seed a default CLI description. The task JSON's `parameters` defines model-specific inputs; no family registration is needed.

**Generate new seeds from an accepted generator:** copy its configuration, change seeds/solve budget, verify the generator hash and provenance, then validate new instances without API credentials.

```bash
cp runs/source-run/config.json configs/new-batch.local.json
# Edit seeds and solve_time_limit in configs/new-batch.local.json.
python -m instance_factory generate \
  --config configs/new-batch.local.json \
  --generator runs/source-run/generator.py \
  --run-dir runs/new-batch
```

Change declared parameters within their validated ranges with `--set name=value`, and pass up to 512 seeds with `--seeds`; more than eight run as an array of compute tasks of eight seeds each. The API equivalent is `POST /api/runs` with `mode: "generate"`, `generator_run_id`, new `seeds`, `solve_time_limit` and optional `parameters`. It preserves the accepted problem and rejects provider, problem or undeclared parameter overrides.

**Resume before review:** copy a prior API run's evidence and specification, load its latest available implementation, then restart the reviews, validation, and eligible repair. This requires the same task and parameters, still uses the API, and writes a fresh run. It does not resume an arbitrary stage or reattach to a running job. `resumed_from.json` records the selected implementation; `upstream_agent_trace/resumed_generator.py` preserves the code used to restart.

```bash
python -m instance_factory run \
  --config runs/source-run/config.json \
  --resume-from runs/source-run \
  --review-feedback-file runs/semantic-feedback.txt \
  --run-dir runs/resumed-run
```

The optional feedback file contains operator review findings as plain text, for example: “Check whether demand can remain backlogged after the final period. If the task requires complete service by the horizon, identify its terminal-backlog constraint or supply a counterexample.” `--review-feedback-file` is available for full `run` commands, with or without resume. Its contents are recorded in `review_feedback.json` and supplied to both semantic reviews and subsequent repair. They do not bypass review or numerical acceptance. Use the task's actual requirements; feedback should not introduce an unrelated modeling restriction.

Commit the workflow source, this event contract and guide, configurations, and validators. Complete run directories and API credentials stay outside version control. See the [README repository layout](README.md) for the upload boundary.
