# Contributing

Thanks for helping improve Pulse. Keep changes focused, preserve the API contract, and add tests
for behavior changes.

## Local checks

Install backend dependencies and development tools:

```bash
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest
python -m ruff check app tests
python -m ruff format --check app tests
```

From the repository root, install frontend dependencies and run:

```bash
npm ci
npm run lint
npm run typecheck
npm run format:check
npm run build
```

Run `npm run format` to apply the configured Prettier style. Use `python -m ruff format app tests`
to format Python files.

## API contracts

`backend/app/schemas.py` owns the original facility, inventory, transfer, MILP, and legacy forecast
request/response models used by those routers. `backend/app/contracts.py` owns the strict contracts
for the event ledger, optimizer, multi-regime forecaster, governance, integrity, copilot, and
simulation APIs. Keep each endpoint on its existing contract family unless a deliberate migration
updates all consumers and tests together.

## Pull requests

- Explain user-visible or API behavior changes.
- Add or update focused tests for changed behavior.
- Document new optimizer constraints and their rejection reasons.
- Include the results of the checks above.
