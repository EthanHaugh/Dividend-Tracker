.DEFAULT_GOAL := help

PY_DIR := python/src
VENV_BIN := python/.venv/bin
PY_VENV_BIN := ../.venv/bin
TS_DIR := ts

.PHONY: help freeze py-deps py-dev-deps install-hooks run-web run-celery-worker run-celery-beat run-fe run-all ts-deps db-migrate db-upgrade

help: ## Show this help message
	@awk 'BEGIN {FS = ":.*##"; printf "\nAvailable commands:\n\n"} /^[a-zA-Z_-]+:.*##/ {printf "  %-20s %s\n", $$1, $$2} END {print ""}' $(MAKEFILE_LIST)

freeze: ## Freeze dependencies into requirements.txt
	pip freeze > requirements.txt

# --------------
#  Install Deps
# --------------	

py-deps: ## Install all depedencies in requirements.txt
	pip install -r requirements.txt

py-dev-deps: ## Install Python development and hook dependencies
	$(VENV_BIN)/python -m pip install -r requirements-dev.txt

install-hooks: ## Install the pre-commit Git hook
	$(VENV_BIN)/pre-commit install

ts-deps: ## Install frontend npm dependencies
	cd $(TS_DIR) && npm install

# --------------
#   Migrations
# --------------

db-migrate: ## Generate a database migration (MESSAGE="...")
	@test -n "$(MESSAGE)" || { echo 'Usage: make db-migrate MESSAGE="describe the schema change"' >&2; exit 2; }
	cd $(PY_DIR) && FLASK_ENV=DEVELOPMENT $(PY_VENV_BIN)/flask --app run.py db migrate -m "$(MESSAGE)"

db-upgrade: ## Apply pending database migrations
	cd $(PY_DIR) && FLASK_ENV=DEVELOPMENT $(PY_VENV_BIN)/flask --app run.py db upgrade

# --------------
#  Async Tasks
# --------------	

run-celery-worker: ## Start Celery worker
	cd $(PY_DIR) && $(PY_VENV_BIN)/celery -A celery_service.celery_run.celery worker --loglevel=info

run-celery-beat: ## Start Celery scheduler
	cd $(PY_DIR) && $(PY_VENV_BIN)/celery -A celery_service.celery_run.celery beat --loglevel=info


# --------------
#   Web Server
# --------------

run-web: ## Start Flask dev server
	$(VENV_BIN)/flask --app $(PY_DIR)/run.py run --debug

run-web-prod: ## Start the production server
	cd $(PY_DIR) && FLASK_ENV=DEVELOPMENT $(PY_VENV_BIN)/waitress-serve --host 127.0.0.1 --port 8080 run:app

run-fe: ## Start frontend dev server
	cd $(TS_DIR) && npm run start

run-all: ## Start web server, frontend, worker, and scheduler together
	@trap 'kill 0' INT TERM EXIT; \
	(cd $(PY_DIR) && FLASK_ENV=DEVELOPMENT $(PY_VENV_BIN)/waitress-serve --host 127.0.0.1 --port 5000 run:app) & \
	(cd $(TS_DIR) && npm run start) & \
	(cd $(PY_DIR) && $(PY_VENV_BIN)/celery -A celery_service.celery_run.celery worker --loglevel=info) & \
	(cd $(PY_DIR) && $(PY_VENV_BIN)/celery -A celery_service.celery_run.celery beat --loglevel=info) & \
	wait

# --------------
#    Testing
# --------------

test-py: ## Run Python tests
	python -m pytest .

test-py-cov: ## Run Python tests with coverage
	python -m pytest ./python/src/tests --cov=python/src --cov-report=term-missing

test-fe: ## Run TS tests
	cd ./ts && npx vitest

test-fe-cov: ## Run TS tests with coverage
	cd ./ts && npx vitest --coverage