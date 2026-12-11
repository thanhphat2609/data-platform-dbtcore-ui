.PHONY: api web test lint format up down demo screenshots dbt-images
api:  ## run the API with reload on :8000 (watches app/ only, not the run workspaces in data/)
	cd apps/api && .venv/bin/uvicorn app.main:app --reload --reload-dir app --port 8000
web:  ## run the web app on :5173
	cd apps/web && npm run dev
test: ## API tests + web typecheck
	cd apps/api && .venv/bin/python -m pytest -q
	cd apps/web && npm run typecheck
lint: ## structure (line and file length), ruff, prettier: what CI checks
	python3 scripts/check_structure.py
	cd apps/api && .venv/bin/ruff check . ../../scripts && .venv/bin/ruff format --check . ../../scripts
	cd apps/web && npm run lint
format: ## apply ruff format and prettier
	cd apps/api && .venv/bin/ruff check --fix . ../../scripts && .venv/bin/ruff format . ../../scripts
	cd apps/web && npm run format
up:   ## start non-prod backing services (checks Docker first)
	@bash infrastructure/non-prod/scripts/check-docker.sh
	docker compose -f infrastructure/non-prod/docker-compose.yml up -d
down:
	@bash infrastructure/non-prod/scripts/check-docker.sh
	docker compose -f infrastructure/non-prod/docker-compose.yml down
demo: ## load the demo (sample warehouse, project, jobs, people, a run) into the running API: see docs
	python3 scripts/demo_data.py

dbt-images: ## build the MySQL and SQL Server dbt images (needs Docker)
	bash infrastructure/dbt-images/build.sh

screenshots: ## refresh docs/images/ui-*.png (needs the API running with sample data)
	cd apps/web && npm run screenshots
