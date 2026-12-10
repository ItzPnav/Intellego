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
# 1. Backend unit & integration tests (27 tests)
.\engine\.venv\Scripts\python.exe .\engine\test_suite.py -v

# 2. Frontend service unit tests (9 tests)
npm --prefix app test

# 3. Production Vite bundle build
npm --prefix app run build

# 4. Full Playwright + Electron End-to-End (E2E) verification
npm --prefix app run e2e
```
