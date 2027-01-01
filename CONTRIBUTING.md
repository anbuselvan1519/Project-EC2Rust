# Contributing to EC2Rust

Thank you for contributing to **EC2Rust**!

## Core Contributors
- **Anbuselvan Sathish** — [@anbuselvan1519](https://github.com/anbuselvan1519)
- **Srivatsan Venkatesan** — [@Srivatsan0405](https://github.com/Srivatsan0405)
- **Loshini Gnanasekaran** — [@Loshini2301](https://github.com/Loshini2301)

## Development Workflow
1. Fork or branch from `main` using descriptive branch names (e.g., `feat/svd-validator`, `fix/uart-mapping`).
2. Keep changes focused and verify both backend and frontend checks before opening a Pull Request:
   ```bash
   # Backend tests
   cd backend
   pytest -v

   # Frontend type-check & production build
   cd frontend
   npm run build
   ```
3. Maintain research integrity:
   - Never fabricate benchmark timings (`timing_available: false` / `N/A` when unmeasured).
   - Tag fallback stages clearly with `[SIMULATED]`.
   - Validate all generated Rust register names, addresses, and access permissions against the uploaded CMSIS-SVD file.
4. Never commit `.env` files, API keys, virtual environments, `node_modules/`, SQLite databases, or runtime `storage/` artifacts.
