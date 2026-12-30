# How to Run Intellego

Intellego ships as a unified **Electron + React/Vite** desktop application that automatically spawns, health-checks, and tears down its **FastAPI** backend sidecar on loopback (`127.0.0.1`).

## Prerequisites
- **Node.js** (v18 or higher; verified on v22.22.0)
- **Python** (v3.11 or higher; verified on Python 3.14.3 with `engine/.venv`)
- **Git** (for repository indexing and Git commit workflows)

---

## Option 1: One-Command Desktop Launch (Recommended)

1. **Install backend dependencies** (first time only):
   ```powershell
   cd engine
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. **Configure environment** (first time only):
   - Copy `.env.example` to `.env` in the repository root.
   - Add your `NEMOTRON_API_KEY` inside `.env` (leave empty or set `INTELLEGO_MOCK_LLM=1` to test offline mock mode).

3. **Install frontend dependencies** (first time only):
   ```powershell
   cd ..\app
   npm install
   ```

4. **Launch Intellego (Electron + Auto-Spawned FastAPI Sidecar):**
   ```powershell
   npm --prefix app run dev
   ```
   Electron automatically launches the Vite renderer, spawns `uvicorn main:app --host 127.0.0.1 --port <negotiated_port>` from `engine/.venv`, verifies `GET /health`, passes the loopback port via `preload.cjs` IPC, and terminates the sidecar cleanly on quit.

---

## Option 2: Manual Two-Terminal Mode (Browser / Vite Debugging)

If you want to run the backend manually on port `8000` while debugging in Vite:

1. **Terminal 1 — FastAPI Sidecar:**
   ```powershell
   cd engine
   .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
   ```
2. **Terminal 2 — Vite Dev Server:**
   ```powershell
   cd app
   npm run dev:vite
   ```
   *(If launching Electron while an external backend is already running on `8000`, set `INTELLEGO_SKIP_SPAWN=1`.)*

---

## Running Automated Verification Suites

```powershell
# 1. Backend unit (47), benchmarks (3), and security/chaos (28) tests — 78 total
.\engine\.venv\Scripts\python.exe -m unittest engine/test_suite.py engine/test_benchmarks.py engine/test_security_and_chaos.py

# 2. Backend & frontend lint checks (both strictly blocking in CI)
.\engine\.venv\Scripts\ruff.exe check engine/
Push-Location app; node node_modules/eslint/bin/eslint.js src --max-warnings=0; Pop-Location

# 3. Frontend unit suites (test_services.js + test_components_and_physics.mjs — 44 total)
npm --prefix app test

# 4. Production Vite bundle build
npm --prefix app run build

# 5. Electron E2E verification
npm --prefix app run e2e

# 6. Exhaustive Chromium + Electron click verification (143 clicks, 19 assertions)
npm --prefix app run e2e:clicks

# 7. Deep UI matrix E2E (150 clicks, 12 keys, 64 assertions — 226 total)
npm --prefix app run e2e:deep

# 8. Packaged Windows binary E2E (real app/release/win-unpacked/Intellego.exe; 35 clicks, 22 assertions)
npm --prefix app run e2e:packaged

# Or run all frontend + E2E suites sequentially
npm --prefix app run test:all
```

---

## Packaging the Desktop App (Windows)

```powershell
# Unpacked app bundle (app/release/win-unpacked/)
npm --prefix app run pack

# Full Windows NSIS installer (app/release/Intellego-0.1.0-win-x64.exe)
npm --prefix app run dist:win
```

`app/electron-builder.yml` targets Windows (`nsis`), macOS (`dmg`), and Linux (`AppImage`) and copies `engine/` into `resources/engine/` (9 clean runtime files including `v2_v3.py`) while excluding `.venv`, `__pycache__`, `.env*`, `.intellego`, `test_*.py`, `test_preview_demo.txt`, `*.pyc`, `*.pyo`, `.pytest_cache`, and `.ruff_cache`. Auto-updates (`electron-updater`) are opt-in only (`autoDownload = false`, checked only when packaged and a feed is configured). IDE companion extensions live in `extensions/` (`vscode/`, `jetbrains/`, `neovim/`).
