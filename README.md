# EC2Rust — Hardware-Aware Embedded C → Rust Migration Platform

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React + Vite + TS](https://img.shields.io/badge/Frontend-React%20%2B%20Vite%20%2B%20TS-61DAFB?logo=react&logoColor=black)](https://vitejs.dev/)
[![License: MIT](https://img.shields.io/badge/License-MIT-F97316.svg)](./LICENSE)

**EC2Rust** is a full-stack, locally runnable web platform implementing the hardware-aware embedded C-to-Rust migration architecture proposed in *EC2Rust: Automating Embedded C to Rust Driver Migration with SVD Mapping and LLMs*.

It orchestrates a **6-stage migration pipeline** combining:
1. **C2Rust Translation** — intermediate unsafe Rust IR (never treated as the final safe driver)
2. **CMSIS-SVD Semantic Register Mapping** — XXE-safe `lxml` parsing (`GPIO`, `UART`, `SPI`, `TIMER` across `ARM_CORTEX_M` and `RISCV`), chained `#define` resolution, and static C safety-hazard detection
3. **AST / Program Slicing + Constrained LLM Refactoring** — local C slice + C2Rust slice + SVD mapping + target PAC abstractions (strictly grounded; no hardcoded MCU assumptions)
4. **Iterative Compiler-in-the-Loop Repair + Automatic SVD Validation** — `rustc` / `cargo clippy` / `cargo-geiger` loop plus `svd_validator.py` rejecting hallucinated peripherals, unknown registers, address mismatches, and access-permission violations
5. **Safe Rust Driver Generation** — measures LOC, remaining `unsafe` block count, and unsafe density directly from the generated Rust
6. **QEMU Bare-Metal Verification & Audit** — explicitly distinguishing emulation evidence from physical hardware equivalence

---

## Research Integrity & Simulation Policy

On startup, the backend probes your host for: `c2rust`, `rustc`, `cargo`, `cargo-clippy`, `cargo-geiger`, `svd2rust`, `qemu-system-arm`, `qemu-system-riscv32`, and `ollama`.
- When a binary is installed and callable, the pipeline executes the **REAL** tool and marks artifacts/metrics as `REAL` / `MEASURED`.
- When a binary is missing (or `LLM_PROVIDER=mock`), that stage runs a deterministic simulation that emits `[SIMULATED]` in live logs and records `"execution_mode": "SIMULATED"` in API responses and UI badges.
- Timing metrics (such as cycle overhead %) are marked `N/A` (`timing_available: false`) whenever hardware/emulator cycle instrumentation is unavailable — never fabricated.

---

## Directory Structure

```text
ec2rust/
├── backend/                # FastAPI, SQLAlchemy (11 models), 6-stage pipeline, SVD validator, SSE logs, pytest suite
├── frontend/               # React + Vite + TypeScript + Tailwind + Monaco + xterm.js + Recharts
├── samples/                # Sample STM32F401 bare-metal UART driver (.c) & CMSIS-SVD (.svd)
├── docker-compose.yml      # Full-stack containerized deployment
├── .env.example            # Environment variable reference
├── CONTRIBUTING.md         # Contribution guide & contributor credits
├── LICENSE                 # MIT License
└── README.md
```

---

## Quick Start

### Option 1: Docker Compose (Recommended)
```bash
cp .env.example .env
# Edit .env to set a strong SECRET_KEY
docker compose up --build
```
- **Frontend UI**: http://localhost:5173
- **Backend API & OpenAPI Docs**: http://localhost:8000/docs

### Option 2: Local Development (Linux / macOS)
```bash
cp .env.example .env

# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

### Option 3: Local Development (Windows PowerShell)
```powershell
Copy-Item .env.example .env

# Backend
cd C:\Users\admin\OneDrive\Documents\projects\ec2rust\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 8000

# Frontend (new terminal)
cd C:\Users\admin\OneDrive\Documents\projects\ec2rust\frontend
npm install
npm run dev
```

---

## Optional Real Toolchain Setup

Install any subset of these tools; EC2Rust automatically detects and uses them:
- **Rust / Cargo / Clippy**: https://rustup.rs (`rustup component add clippy`)
- **cargo-geiger**: `cargo install cargo-geiger`
- **c2rust**: https://github.com/immunant/c2rust
- **svd2rust**: `cargo install svd2rust`
- **QEMU**: `qemu-system-arm` / `qemu-system-riscv32`
- **Ollama**: https://ollama.com (`LLM_PROVIDER=ollama`, `OLLAMA_MODEL=codellama:7b`)
- **OpenAI-compatible API**: set `LLM_PROVIDER=openai`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`

---

## Running Tests & Build Checks

```bash
# Backend unit + full E2E pipeline tests (zero external binaries required)
cd backend
pytest -v

# Frontend TypeScript + Vite production build
cd frontend
npm run build
```

---

## Security Notes
- No hardcoded production secrets (set `SECRET_KEY` via `.env`).
- All subprocess calls use explicit argument lists with timeouts (`shell=False`).
- Uploaded filenames are sanitized, extensions/sizes validated, and path traversal blocked.
- Every project, job, verification, and report endpoint enforces authenticated ownership checks.
- Foreign-key cascades ensure deleting a project cleans up its dependent DB rows and storage directory.

---

## Contributors

| Name | GitHub | Role |
| --- | --- | --- |
| **Anbuselvan Sathish** | [@anbuselvan1519](https://github.com/anbuselvan1519) | Project Lead & Migration Pipeline Architecture |
| **Srivatsan Venkatesan** | [@Srivatsan0405](https://github.com/Srivatsan0405) | Backend Architecture & Core Services Engineer |
| **Loshini Gnanasekaran** | [@Loshini2301](https://github.com/Loshini2301) | Database & Frontend Engineer |

---

## License

This project is licensed under the [MIT License](./LICENSE).
