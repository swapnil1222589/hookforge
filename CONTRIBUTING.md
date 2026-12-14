# Contributing to HookForge

Thank you for contributing to HookForge!

## Development Workflow

1. Fork the repository and create a feature branch from `main`.
2. Set up the backend (`cd backend && pip install -e ".[dev]"`) and frontend (`cd frontend && npm install`).
3. Make focused, well-tested changes following our code quality standards:
   - Python: type-annotated async SQLAlchemy 2 / Pydantic v2, linted with `ruff check app tests`.
   - TypeScript/Vue: strict TypeScript (`npm run typecheck`), Vue 3 `<script setup>`, tested with Vitest (`npm test`).
4. Never commit `.env` files, real signing secrets, or credentials. 
5. Run all checks before opening a pull request:
   ```bash
   cd backend && ruff check app tests && pytest -v
   cd ../frontend && npm run typecheck && npm test && npm run build
   ```
6. Open a pull request using `.github/PULL_REQUEST_TEMPLATE.md`.

## Security Changes

If your change affects authentication, RBAC, cryptography, signature verification, or SSRF protection, please include dedicated regression tests in `backend/tests/test_security_ssrf.py` or `backend/tests/test_auth_workspaces.py`..
