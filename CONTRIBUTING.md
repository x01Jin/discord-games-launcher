# Contributing

Bug reports, fixes, and focused improvements are welcome. Before opening a large change, open an issue so we can agree on the approach first.

## Local setup

You need Windows 10 or 11 (64-bit), Node.js 22+, and Python 3.12+ (via `uv` or a standard venv).

### Backend

```powershell
uv venv --python 3.12
uv pip install -r requirements.txt
```

### Frontend

```powershell
cd frontend
npm ci
npm run build
```

For live frontend reload during development, start Vite in one terminal and point the desktop shell at it in another:

```powershell
# Terminal 1
cd frontend
npm run dev

# Terminal 2
$env:DCGL_FRONTEND_URL = "http://localhost:5173"
uv run --no-project python main.py
```

### Dummy executable template

To test launching dummy games or building `dcgl.exe`, build the template binary once:

```powershell
uv run --no-project python templates/build_dummy.py
```

## Checks before opening a PR

Run both backend and frontend checks locally:

```powershell
uv run --no-project ruff check launcher main.py templates tests
uv run --no-project pyright
uv run --no-project pytest -q
```

```powershell
cd frontend
npm run lint
npm run build
```

## Pull request guidelines

- Keep each PR focused on one bug or feature.
- Add or update unit tests for backend behavior changes.
- Do not commit build outputs (`dist/`, `build/`, `frontend-dist/`, `templates/dist/`).
- Do not include Discord tokens, personal account IDs, or real user data in tests or screenshots.
- Explain what changed and how you tested it in the PR description.
