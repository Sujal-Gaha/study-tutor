.PHONY: setup dev dev-api dev-web test test-api test-web lint lint-api lint-web typecheck api-types demo demo-fake

API_DIR := apps/api
# Override when 8000 is taken: `make dev API_PORT=8010`. The Vite proxy reads it too.
API_PORT ?= 8000
export API_PORT

setup:
	cd $(API_DIR) && uv sync
	pnpm install
	@test -f $(API_DIR)/.env || cp $(API_DIR)/.env.example $(API_DIR)/.env
	@# .env holds the JWT signing secret: anyone who can read it can forge a login.
	@chmod 600 $(API_DIR)/.env
	@grep -q '^TUTOR_JWT_SECRET=' $(API_DIR)/.env || \
		echo "TUTOR_JWT_SECRET=$$(cd $(API_DIR) && uv run python -c 'import secrets; print(secrets.token_urlsafe(48))')" >> $(API_DIR)/.env

# Runs the API (port 8000) and the web dev server (port 5173) together.
dev:
	$(MAKE) -j2 dev-api dev-web

dev-api:
	cd $(API_DIR) && uv run uvicorn study_tutor.main:create_app --factory --reload --host 127.0.0.1 --port $(API_PORT)

dev-web:
	pnpm dev:web

test: test-api test-web

test-api:
	cd $(API_DIR) && uv run pytest

test-web:
	pnpm test

lint: lint-api lint-web

lint-api:
	cd $(API_DIR) && uv run ruff check . && uv run ruff format --check .

lint-web:
	pnpm lint

typecheck:
	cd $(API_DIR) && uv run mypy src
	pnpm typecheck

# Regenerates the shared TypeScript API types from the FastAPI OpenAPI schema.
api-types:
	cd $(API_DIR) && uv run python -m study_tutor.openapi > ../../packages/api-types/openapi.json
	pnpm --filter @study-tutor/api-types generate

# Scripted study session that survives a simulated restart. `demo` needs Ollama; `demo-fake` does not.
demo:
	cd $(API_DIR) && uv run python -m study_tutor.demo

demo-fake:
	cd $(API_DIR) && uv run python -m study_tutor.demo --fake
