# Build and release

Two binaries are produced: `templates/dist/DummyGame.exe` (built by `templates/build_dummy.py`) and the distributable single-file `dist/dcgl.exe` (built by PyInstaller via `dcgl.spec`).

## Local build

With `uv` and Node.js 22+ installed on Windows:

```powershell
# 1. Build the React frontend -> frontend-dist/
cd frontend
npm ci
npm run lint
npm run build
cd ..

# 2. Set up Python 3.12 environment
uv venv --python 3.12
uv pip install -r requirements.txt

# 3. Build DummyGame.exe template -> templates/dist/DummyGame.exe
uv run --no-project python templates/build_dummy.py

# 4. Build single-file dcgl.exe -> dist/dcgl.exe
uv run --no-project pyinstaller --clean --noconfirm dcgl.spec
```

`launcher/__init__.py` is the single source of truth for `__version__`. `dcgl.spec` reads it directly to populate the Windows `VSVersionInfo` file/product version metadata.

## Single-file vs folder layout

- Default (`DCGL_ONEFILE=1`): builds a single self-contained `dist/dcgl.exe` (~39 MB). This is what GitHub Releases ship and what the in-app updater downloads.
- Folder build (`$env:DCGL_ONEFILE = "0"`): faster startup during local iteration (`dist/dcgl/dcgl.exe`).

## App icon

`dcgl.spec` embeds `assets/icon.ico` (generated from `assets/dcgl.png` with Pillow across sizes 16 to 256). If Windows Explorer caches an old icon after a rebuild, run `ie4uinit.exe -show` or restart Explorer.

## Automated CI/CD and releases

GitHub Actions handles verification and publishing automatically:

- **`.github/workflows/ci.yml`** (every push to `main` and every PR):
  - `Backend` (Windows): `ruff`, `pyright`, `pytest`
  - `Frontend` (Ubuntu): `npm ci`, `npm audit --audit-level=moderate`, `oxlint`, `tsc -b && vite build`
  - `Windows Package Smoke Build`: builds `DummyGame.exe` and `dcgl.exe`, validates the Windows PE header, writes `SHA256SUMS.txt`, and uploads a 7-day preview artifact.
- **`.github/workflows/release.yml`** (tag push `v*.*.*` or manual dispatch):
  - Verifies the git tag matches `__version__` in `launcher/__init__.py`.
  - Runs all frontend and backend checks.
  - Builds `DummyGame.exe`, `dcgl.exe`, and `SHA256SUMS.txt`.
  - Publishes a GitHub Artifact Build Provenance attestation.
  - Creates or updates the GitHub Release with `dcgl.exe`, `SHA256SUMS.txt`, and generated release notes.
- **`.github/workflows/codeql.yml`**: runs CodeQL security scanning for Python and JavaScript/TypeScript on push, PR, and weekly schedule.

To cut a release:

1. Update `__version__` in `launcher/__init__.py` and commit to `main`.
2. Tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. Watch the `Release` workflow publish `dcgl.exe` and `SHA256SUMS.txt` automatically.
