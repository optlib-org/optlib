---
name: optlib-workflow
description: Build an instance generator for a new optimization problem with the OPTLIB workflow, which studies the sources of a problem, writes a generator, reviews it and accepts it only after compute jobs have solved and checked its instances. Use when the user wants instances of a problem that the OPTLIB library does not contain, wants a generator built from a paper, a problem description or a MIPLIB instance name, or needs to install, configure, run, monitor, resume or debug an OPTLIB workflow run.
---

# OPTLIB workflow

The OPTLIB workflow writes an instance generator for a problem. Given a description, source links or a MIPLIB instance
name, it retrieves the sources that define the problem, writes a specification and a generator with a model API,
reviews the generator, and validates its instances in compute jobs. A rejected generator is repaired from the concrete
failure, up to four times. An accepted run becomes a library entry with the same layout as the problems of the
OPTLIB library.

Before starting a run, check that the library does not already hold the problem: use the `optlib` skill
(`scripts/find_problems.py` in its folder) or search https://optlib.org/library. A run calls a model
API many times and takes from tens of minutes to a few hours.

Run every command below from the root of a clone of https://github.com/optlib-org/optlib.

## 1. Install

The workflow requires Python 3.11 or later.

```bash
git clone https://github.com/optlib-org/optlib.git && cd optlib
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
pip install -e . --no-deps
```

Ask the user before creating environments or installing packages on their machine. The web interface is optional and
needs Node 22 (`cd web && npm ci && npm run build`, then `python run.py serve --port 8765`); the command line below
does not need it.

## 2. Choose where compute jobs run

Generation, solving and validation run as compute jobs. Write `configs/compute.local.json` (ignored by Git), starting
from `configs/compute.example.json`:

```json
{"backend": "local", "max_cpus": 8, "environment": "/path/to/optlib/.venv"}
```

- `local` runs jobs on this machine's CPUs, at most `max_cpus` at once across every run of the user.
- `slurm` submits batch jobs; add `"slurm": {"account": "...", "partition": "..."}`. On a cluster whose login nodes
  must not compute, use this backend and never `local`.

Then check the machine:

```bash
python -m instance_factory compute show     # the backend, CPU cap, environment and sandbox in effect
python -m instance_factory compute check    # submits a small job that tests the environment and the sandbox
```

Generated code runs in a sandbox without network access, built on user namespaces (`unshare`). If `compute check`
reports that the sandbox is unavailable, tell the user. Do not switch to `"sandbox": "none"` unless the user accepts
running generated code without isolation.

## 3. Configure the model provider

The workflow reads its model provider from environment variables. Ask the user which provider and model to use:
every run is billed to that provider or counts against that subscription.

| `OPTLIB_PROTOCOL` | Calls | Also needs |
| --- | --- | --- |
| `chat_completions` (default) | `POST {base_url}/chat/completions` | `OPTLIB_BASE_URL`, `OPTLIB_MODEL`, `OPTLIB_API_KEY` |
| `anthropic_messages` | `POST {base_url}/messages` | `OPTLIB_BASE_URL`, `OPTLIB_MODEL`, `OPTLIB_API_KEY` |
| `openai_responses` | `POST {base_url}/responses` | `OPTLIB_BASE_URL`, `OPTLIB_MODEL`, `OPTLIB_API_KEY` |
| `claude_code` | `claude -p` under the user's Claude login | `OPTLIB_MODEL` only |
| `codex_cli` | `codex exec` under the user's Codex login | `OPTLIB_MODEL` only |

The simplest setup uses the user's own Claude Code or Codex login, with no key and no base URL:

```bash
export OPTLIB_PROTOCOL=claude_code    # or codex_cli
export OPTLIB_MODEL=<model ID>
```

The command-line protocols wait for the subscription's usage limit to reset when they reach it. For an API, the user
sets the variables themselves. Never ask the user to paste a key into the conversation, and never write a key into a
file or into a command you run. Give the user these lines to run in their own shell before starting you, with their
values in place of the placeholders:

```bash
export OPTLIB_PROTOCOL=chat_completions    # or anthropic_messages, openai_responses
export OPTLIB_BASE_URL=https://your-provider.example/v1
export OPTLIB_MODEL=model-a
export OPTLIB_API_KEY=your-api-key
```

Alternatively the user copies `.env.example` to `.env` in the clone (Git ignores it) and fills it in; then load it in the
same command as every workflow command: `set -a; . ./.env; set +a; python -m instance_factory ...`. `.env.example`
also lists the optional variables (a web search endpoint, thinking, the output-token limit, JSON mode).

Check the setup without showing the key:

```bash
test -n "$OPTLIB_API_KEY" && echo set    # for an API; prints nothing when the key is missing
python -m instance_factory provider      # the provider a run would use, without its key; no model call
```

A missing or invalid variable stops `provider` (and a run) with a message that names the variable, never its value.
With several providers, such as a separate reviewer (`--review-credentials`), a JSON provider file outside the
repository with the same settings (`{"protocol": ..., "base_url": ..., "model": ..., "api_key": ...}`), written by
the user, is passed with `--credentials`; it takes precedence over the variables.

## 4. Write the task

The task file states the problem. Start from `configs/custom-problem.example.json`:

```json
{
  "title": "Production planning with service levels",
  "description": "Generate multi-item lot-sizing instances with service-level restrictions on backlogged periods ...",
  "miplib_instance": "lotsize",
  "source_urls": ["https://optimization-online.org/2010/12/2844/"],
  "data_requirements": "Seasonal nonnegative demand with seeded variation; item-dependent costs ...",
  "allow_synthetic_data": true,
  "parameters": {"items": 4, "periods": 24}
}
```

- `description`: the application, its decisions, its constraints and its objective, in the user's terms. Only this
  field is required.
- `source_urls`: papers or pages that state the problem. The workflow defines the problem from a retrieved source
  that states it, and searches for one itself; a link the user knows saves that search. A task without a MIPLIB
  instance and without any available source is defined by its own description, and its entry has the Imitation level.
- `miplib_instance`: a MIPLIB 2017 instance name, when the problem is the one behind that instance.
- `data_requirements`: requested distributions, sizes and variations of the data.
- `allow_synthetic_data`: `false` stops the run when real data are missing instead of synthesizing them.
- `parameters`: problem parameters with starting values, as finite JSON values.

Write the description from what the user asked. When the problem is ambiguous (the objective, a hard versus soft
constraint, the decision variables), ask the user instead of choosing.

The workflow builds MILP generators by default. For another collection, copy `configs/default.json`, add
`"collection": "convex-qp"` (or `nonconvex-qp`, `miqp`, `qubo`, `sdp`) and pass the copy as `--config`. The
configuration also sets the seeds, the solve limit per instance (`solve_time_limit`, seconds) and `max_repairs`.
An SDP is validated by BRISK, an open-source interior-point SDP solver: `python -m instance_factory solvers install
brisk` builds it into the environment (it needs git, make, a C compiler and BLAS/LAPACK; Linux and macOS). On a cluster,
run that command inside a compute job.

## 5. Run and follow the run

```bash
python -u -m instance_factory run \
  --config configs/default.json \
  --problem-file task.json \
  --run-dir runs/<new-name> > runs/<new-name>.log 2>&1 &
```

Each run needs a new `--run-dir`. The task can also be given as flags (`--description`, repeated `--source-url`,
`--miplib-instance`, `--data-requirements`) instead of `--problem-file`. Run it in the background, and look at its
progress every few minutes, not continuously:

```bash
python -m instance_factory status --run-dir runs/<new-name>
python -m instance_factory flow     # the stages and events a run goes through
```

A run goes through source intake, problem definition, specification, implementation, static checks, review, an
independent cross-check, compute jobs, acceptance and publication.

## 6. Use the result

An accepted run holds:

- `generator.py`, the accepted generator, with `specification.json`, `source_registry.json` and `problem.json`;
- `attempt_N/instances/seed_S/`, the validated instances (`model.mps.gz` or the collection's model file, `data.json`,
  `solution.json`, `manifest.json`);
- `publish/`, the library entry: `publish/library/<collection>/<family>/<version>/` and, in `publish/site/`, the
  page record and `<family>.zip`.

`<family>.zip` works like a download from the library: unpack it and use `python generate.py --describe`,
`--seeds`, `--scale` and `--check` as the `optlib` skill describes. To make more instances in compute jobs without
model calls:

```bash
python -u -m instance_factory generate --config runs/<name>/config.json \
  --generator runs/<name>/generator.py --run-dir runs/<name>-more --seeds 101,102,103,104
```

`--seeds` takes a comma-separated list of up to 512 seeds, and `--set NAME=VALUE` changes a declared parameter within
its validated range.

## 7. When a run fails

The last event of `status` gives the reason, and the run folder keeps every rejected attempt with its feedback.

- Repairs ran out: read the last attempt's feedback. Clarify the task (a source link, the objective, the data) and
  start a new run.
- Missing essential detail or no defining source: add a source link or the missing detail to the task.
- A failed API call or compute job: fix the provider or the compute settings (`compute check`), then start again.
  When the run already holds a complete specification and implementation, `--resume-from runs/<old>` with a new
  `--run-dir` repeats review and validation without writing the generator again.

Report the outcome to the user with the run folder, the final status and, for an accepted run, the entry's family,
collection and level.

## 8. Submitting the entry to OPTLIB

An accepted entry joins the OPTLIB library through a pull request that adds its folder. Follow
https://optlib.org/contribute.txt (`web/public/contribute.txt` in the clone): it states what becomes
public, installs the entry with `python -m instance_factory library install runs/<name> --contributor <handle>`,
runs the entry's checks with `scripts/check_contribution.py`, the check the pull request runs, and opens the pull
request. Tell the user what becomes public before they decide to submit.
