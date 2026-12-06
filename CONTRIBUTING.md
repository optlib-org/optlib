# Contributing to OPTLIB

OPTLIB grows through new problems, each a generator that the OPTLIB workflow writes and validates, and through
changes to the workflow, the website and the documentation. Both arrive as pull requests on
[optlib-org/optlib](https://github.com/optlib-org/optlib), and the maintainers review each one.

## Contribute a problem with a coding agent

A coding agent that can run a shell, git and Python on your machine, such as Claude Code or Codex, can run the
workflow for one problem and open the pull request that adds it. Give the agent this instruction:

```text
Follow https://optlib.org/contribute.txt to contribute a problem to OPTLIB.
```

The file is also in the repository as [web/public/contribute.txt](web/public/contribute.txt). It states what becomes
public with the pull request, and it takes the agent through the installation, the run with your model provider and
compute backend, the installation of the accepted entry with
`python -m instance_factory library install RUN --contributor HANDLE`, the entry's checks and the pull request. The
agent asks you for a description of the problem and for at least one paper or other source that states it. It never
asks for a key: the model provider comes from environment variables that you set in your own shell before starting
the agent, or in a `.env` file filled in from [.env.example](.env.example). A Claude Code or Codex login needs only
`OPTLIB_PROTOCOL` (`claude_code` or `codex_cli`) and `OPTLIB_MODEL`; a model API also needs `OPTLIB_BASE_URL` and
`OPTLIB_API_KEY`. One pull request adds one problem, and its description follows [the pull request template](.github/pull_request_template.md).
[skills/optlib-workflow/SKILL.md](skills/optlib-workflow/SKILL.md) describes the workflow for a person who runs it
without an agent.

## Request a problem

A problem can also be requested from the maintainers with the
[Request a problem](https://github.com/optlib-org/optlib/issues/new?template=request-a-problem.yml) issue form. The
form asks for a description of the problem and at least one source that states it, and optionally for its collection,
a MIPLIB 2017 instance and requirements on the data. After a maintainer approves the request, the workflow builds and
validates the generator.

## The pull request check

A pull request that adds or changes files under `library/` runs `scripts/check_contribution.py` through
[.github/workflows/check-contribution.yml](.github/workflows/check-contribution.yml). For each added or changed
entry, the check verifies the structure of the entry, generates seeds 1 and 2 at the defaults, checks their
feasibility witnesses and measures the triviality criteria of [library/triviality.json](library/triviality.json).
The criteria judge an instance trivial by its structure rather than by the time one solver takes. Identical models
for different seeds, an instance that the reference solver proves infeasible or unbounded, a model that splits into
small independent parts and a model that presolve solves or almost empties fail the check. A MILP or MIQP solved at
the root node, a constant objective, an all-zero optimal solution and an optimum reached in under one second are
reported to the reviewers. The reference solvers are HiGHS, SCIP and BRISK, each on one thread within 60 seconds.
The same check runs locally on an installed entry:

```bash
python scripts/check_contribution.py --entries library/<collection>/<family>/<version>
```

## Run the tests

The Python tests need the packages of `requirements.lock`:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock
python -m pytest tests -q
```

The tests mock the model provider and the compute backend, so they make no model calls and submit no jobs; they
ignore the provider variables of the shell (`OPTLIB_BASE_URL`, `OPTLIB_API_KEY` and the others in
[.env.example](.env.example)) and need no provider. The tests
that solve models or run generated code run only in a compute job and skip themselves elsewhere: inside a Slurm job
(`srun python -m pytest tests -q`), or with `OPTLIB_JOB_ID` set on a machine where computing is allowed
(`OPTLIB_JOB_ID=local python -m pytest tests -q`). Tests that need BRISK or HiGHS skip themselves where these solvers
are not installed.
[.github/workflows/tests.yml](.github/workflows/tests.yml) runs the suite on every push to `main` and on every pull
request. The website's types are checked with `npm ci` and `npm run typecheck` in `web/`.

## License

Contributions are released under the licenses of the repository: the [MIT License](LICENSE) for the code, and the
Creative Commons Attribution 4.0 International License ([library/LICENSE](library/LICENSE)) for the data and text of
the library.
