.PHONY: api web test up down screenshots
api:  ## run the API with reload on :8000 (watches app/ only, not the run workspaces in data/)
	cd apps/api && .venv/bin/uvicorn app.main:app --reload --reload-dir app --port 8000
web:  ## run the web app on :5173
	cd apps/web && npm run dev
test: ## API tests + web typecheck
	cd apps/api && .venv/bin/python -m pytest -q
	cd apps/web && npm run typecheck
up:   ## start non-prod backing services
	docker compose -f infrastructure/non-prod/docker-compose.yml up -d
down:
	docker compose -f infrastructure/non-prod/docker-compose.yml down

screenshots: ## refresh docs/images/ui-*.png (needs the API running with sample data)
	cd apps/web && npm run screenshots
