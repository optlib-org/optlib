# Independent deployment

OPTLIB has two deployment modes: a public static website, and an authenticated workspace that runs the Python workflow. Both use the same React frontend. No ChatGPT account, website platform SDK, or model-vendor hosting is required.

## GitHub Pages

GitHub Pages serves the library with a page for each problem and its downloads, the documentation, the workflow page and the configuration interfaces. It can prepare and export custom task requests and provider settings. Live custom generation runs in the Python service described below.

The website address is [OPTLIB](https://optlib.org/), from [optlib-org/optlib](https://github.com/optlib-org/optlib). The latest successful Pages deployment shows the published commit. Its project base path is `/optlib/`; the workflow reads this from GitHub Pages rather than hard-coding the repository name. For forks or custom domains, use the URL reported by that repository's successful deployment.

The repository includes [.github/workflows/pages.yml](.github/workflows/pages.yml). After pushing the repository to GitHub:

1. Open [Settings → Pages](https://github.com/optlib-org/optlib/settings/pages) and choose **GitHub Actions** as the build and deployment source. The workflow expects Pages to be enabled; it does not enable the site itself.
2. Run the **Deploy OPTLIB to GitHub Pages** workflow, or push a frontend change to `main`. Automatic deployment is triggered by changes to `web/**` or the workflow itself.
3. Inspect the build and deployment jobs. The deployment job's URL is the website address; use the actual reported URL.

The workflow installs the locked frontend dependencies, checks TypeScript, builds the Pages output in `web/dist/pages/`, and publishes only that directory. It uses the Pages base path so JavaScript, CSS, downloads, and navigation work under a project URL such as `/REPOSITORY/` as well as a root domain. The route export creates entry files for `/library/` and each collection's and problem's page, `/workflow/`, `/docs/`, `/usage/`, `/workspace/`, `/providers/` and `/developers/`, so bookmarked URLs and reloads work on static hosting.

After changing the backend API contract, regenerate its static documentation before building and committing:

```bash
python scripts/export_api_schema.py
```

This exports the public schema to `web/public/openapi.json` without running a model, solver, or live service. Re-export the schema after backend API changes. The Python service and the Pages website are deployed separately.

For a build on a development machine or CI runner with Node 22.22.2:

```bash
cd web
npm ci --no-audit --no-fund
npm run typecheck
OPTLIB_BASE_PATH=/optlib/ npm run build:pages
```

For a fork, replace `optlib` with its project URL segment; use `/` for a root domain. The GitHub Actions workflow obtains this base path from Pages automatically. On a Slurm cluster, use the build job below instead of running the build on a login node.

The website bundle includes the library's entries and the public OpenAPI schema. It excludes `.factory/`, `.env`, provider files, raw experiment traces, full results, environments, and downloaded papers. GitHub Pages publishes static assets; repository visibility alone should not be treated as access control for the resulting website.

A custom domain can be configured in the repository's Pages settings after the first deployment. Domain ownership and DNS are separate from building the application. Do not put model API credentials in repository variables, the static build, or frontend environment variables; the website has no reason to receive them during deployment.

## Live workspace on a cluster

The live service serves the frontend and API on a single local origin. The static GitHub Pages site does not reach into the service's host or read its credentials. Open the local workspace through SSH forwarding when you want to configure a real provider or launch a run.

Build the frontend on a compute node, with the machine's variables set (`SBATCH_ACCOUNT`, `SBATCH_PARTITION`, `OPTLIB_ENVIRONMENT`; see [Machine settings](#machine-settings)):

```bash
mkdir -p logs
sbatch --test-only scripts/build_web.sbatch
sbatch --parsable scripts/build_web.sbatch
```

Record the job ID and inspect `squeue`, then `sacct`, `seff`, and the job logs. Once the build succeeds, start the lightweight service on the login host, with the model provider's variables loaded from `.env` (a filled-in copy of [`.env.example`](.env.example); see [PRODUCT.md](PRODUCT.md#the-default-provider)):

```bash
set -a; . ./.env; set +a
bash scripts/start_product.sh --port 18765
hostname -f
```

On your computer, connect to that exact host, the name `hostname -f` printed:

```bash
ssh -N -L 18765:127.0.0.1:18765 <user>@<login-host>
```

Open the authenticated local link printed by the server. The access token is exchanged for an HttpOnly session cookie and removed from the address bar. From the homepage, choose Quick Start or Open workspace. The service remains bound to loopback and accepts local-origin requests; this configuration is designed for personal access through the tunnel.

The login process handles HTTP requests, model API calls, bounded source retrieval, and Slurm orchestration. Discovery uses the selected model's research plan, the publications a MIPLIB instance page cites, OpenAlex, Semantic Scholar, arXiv, Optimization Online and ZIB-Opus searches, the model provider's own web search when the provider configuration names one (`search_endpoint`), public document retrieval, and linked papers. Generation, solving, tests, and frontend builds run as compute jobs (Slurm jobs under `SBATCH_ACCOUNT`, or local CPUs). Provider profiles and workspace tokens are private server files. Working artifacts live in `$OPTLIB_SCRATCH/product-runs/`; accepted runs are copied to `results/product-runs/` in the repository.

Custom tasks need no family registration. The generic worker validates the models of every collection of the library: MILPs, QPs and SDPs ([AGENT_FLOW.md](AGENT_FLOW.md#scope)); its validation establishes structural and numerical checks, not application semantics. See [AGENT_FLOW.md](AGENT_FLOW.md) for evidence limits, inferred model assumptions, and inconclusive-solve behavior.

Keep the service process and SSH tunnel alive while using the live interface. Generation continues when the browser disconnects or the service stops; a run's cancel control stops it and its compute jobs.

## Machine settings

Each machine supplies its paths and scheduler account through environment variables, kept in a shell file outside the
repository. Further overrides go in `configs/*.local.json`, which Git ignores; the compute backend is set in
`configs/compute.local.json` (see the website's Documentation).

| Variable | What it sets | Default |
| --- | --- | --- |
| `OPTLIB_ENVIRONMENT` | The Python environment that `scripts/setup.sh` creates and compute jobs activate | the orchestrator's own |
| `OPTLIB_CREDENTIALS` | A provider file, the default provider of the commands and the service when no `OPTLIB_BASE_URL`, `OPTLIB_API_KEY` or `OPTLIB_PROTOCOL` is set | none |
| `OPTLIB_SCRATCH` | Temporary runs and caches of the web service, the browser checks and the package managers | `cache/` in the repository |
| `SBATCH_ACCOUNT`, `SBATCH_PARTITION` | The Slurm account and partition of compute jobs and of the `scripts/*.sbatch` jobs | none |
| `OPTLIB_LOGIN_HOSTS` | A regular expression of login host names, on which the local backend does not compute | `login` |
| `OPTLIB_PROVENANCE_DIR` | This machine's record of the runs that built its library entries | `.factory/provenance` |
| `OPTLIB_NODE_BIN`, `OPTLIB_BROWSER_LIBS` | Node.js 22 and shared libraries for the headless browser of the website checks | none |
| `OPTLIB_PYTHON` | The interpreter that `scripts/start_product.sh` runs | `$OPTLIB_ENVIRONMENT/bin/python` |

```bash
export OPTLIB_ENVIRONMENT=$HOME/envs/optlib
export OPTLIB_SCRATCH=<scratch directory>/optlib
export SBATCH_ACCOUNT=<account> SBATCH_PARTITION=<partition>   # on a Slurm cluster
```

The model provider has its own variables, `OPTLIB_PROTOCOL`, `OPTLIB_BASE_URL`, `OPTLIB_MODEL`, `OPTLIB_API_KEY` and
the optional settings that [`.env.example`](.env.example) lists, described in
[PRODUCT.md](PRODUCT.md#the-default-provider). They hold a key, so they stay in `.env` or in the shell that starts the
service, not in a shared machine file.

## Other static hosts

`web/dist/local/` contains the build for a website mounted at `/`; `web/dist/pages/` is the Pages build with the configured base path. Serve the appropriate output directory with a static web server. Route entry files make deep links work without a framework server.

A standalone static deployment serves the library with its downloads and the configuration export. A live workspace needs the Python service, with its compute profile (`configs/compute.local.json`) and access controls for the host; the supplied service listens on localhost only.

## Verification

The verification suite covers backend intake and provider boundaries, generator reuse, and generic data/solution integrity. Browser checks exercise the local workspace, static hosting and a repository subpath, including navigation, library downloads, provider configuration and task requests. Mocked API tests do not make paid model calls. Their results establish the checked code revision's behavior; a separate real workflow is needed to demonstrate a particular provider/task combination.

```bash
sbatch --parsable scripts/check_product.sbatch
```

Inspect both test output and Slurm accounting before considering the deployment verified. On GitHub,
[.github/workflows/tests.yml](.github/workflows/tests.yml) runs the Python suite on every push to `main` and on every
pull request. For API usage and provider protocol details, see [PRODUCT.md](PRODUCT.md). For the implemented workflow and its limits, see [AGENT_FLOW.md](AGENT_FLOW.md).
