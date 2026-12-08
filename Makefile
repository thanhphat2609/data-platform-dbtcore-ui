.PHONY: api web test up down screenshots
api:  ## run the API with reload on :8000
	cd apps/api && .venv/bin/uvicorn app.main:app --reload --port 8000
web:  ## run the web app on :5173
	cd apps/web && npm run dev
test: ## API tests + web typecheck
	cd apps/api && .venv/bin/python -m pytest -q
	cd apps/web && npm run typecheck
up:   ## start non-prod backing services
	docker compose -f infrastructure/non-prod/docker-compose.yml up -d
down:
	docker compose -f infrastructure/non-prod/docker-compose.yml down

screenshots: ## refresh docs/images/ui-runs-*.png from the built app
	cd apps/web && npm run screenshots
