# OPTLIB website

Standalone React/Vite frontend for the provider-neutral optimization instance API.

The default entry point is a product homepage. Quick Start guides visitors into the workspace; Documentation explains how to generate instances from the library, check solutions, install the service, connect model providers and read a run's outputs; API Reference describes the REST endpoints.

- `npm run build:local`: outputs `dist/local/` for the Python service.
- `npm run build:pages`: outputs `dist/pages/` for GitHub Pages, using `/optlib/` by default. Set `OPTLIB_BASE_PATH` for a different repository or `/` for a root domain.
- `npm run build`: builds both targets.
- `npm run typecheck`: checks TypeScript.

Install dependencies with `npm ci` before the first build. The checked-in GitHub Actions workflow builds and deploys the static Pages target. No model API secrets are needed by the frontend or the Pages workflow.

Both targets use the same components. The static website provides documentation and a clearly labelled interactive sample. The live local service handles authenticated provider configuration, agent orchestration, compute jobs, and artifact downloads.

See [PRODUCT.md](../PRODUCT.md) for local startup and API use, and [DEPLOYMENT.md](../DEPLOYMENT.md) for GitHub Pages setup. This frontend has no ChatGPT sign-in, Sites plugin, or Cloudflare Worker dependency.
