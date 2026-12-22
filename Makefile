PYTHON ?= python3
VENV := .venv/bin

.PHONY: run install test agent check

run: install
	$(VENV)/python -m uvicorn home_search.app:create_app --factory --host 127.0.0.1 --port 8000 --no-access-log

install: $(VENV)/uvicorn web/out/index.html

$(VENV)/uvicorn: requirements.txt
	$(PYTHON) -m venv .venv
	$(VENV)/python -m pip install -r requirements.txt
	touch $@

web/out/index.html: web/package.json web/package-lock.json web/next.config.mjs web/postcss.config.mjs web/tsconfig.json $(wildcard web/app/*)
	cd web && npm ci --no-fund --no-audit && NEXT_TELEMETRY_DISABLED=1 npm run build

test: install
	$(VENV)/python -m pip install -r requirements-test.txt
	$(VENV)/python -m unittest -v
	cd web && npm run typecheck

agent: $(VENV)/uvicorn
	$(VENV)/python -m home_search.voice --create

check: $(VENV)/uvicorn
	$(VENV)/python -m home_search.voice --check
