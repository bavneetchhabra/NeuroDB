.PHONY: setup up down migrate seed reset test demo web browser
setup:
	docker compose version
	python3 infra/setup.py
	docker compose build api
	npm --prefix apps/web ci
	$(MAKE) web
up:
	docker compose up -d db api worker
down:
	docker compose --profile checks down
migrate:
	docker compose up -d --wait db
	docker compose exec -T db sh /docker-entrypoint-initdb.d/s05.sh
	docker compose run --rm migrate
seed:
	docker compose run --rm seed
reset:
	docker compose run --rm seed python -m neurodb.seed --fresh
test:
	python3 -m unittest discover -s tests -v
	docker compose up -d --force-recreate --wait testdb testlab
	docker compose run --rm checks
demo: up
	$(MAKE) migrate
	$(MAKE) seed
	@echo http://127.0.0.1:8000/
web:
	npm --prefix apps/web run build
browser:
	npm --prefix apps/web test

.PHONY: review-browser
review-browser: web
	sh infra/check-review.sh

.PHONY: generate benchmark lab-browser
ORDERS ?= 10000
SEED ?= 42
generate:
	docker compose run --rm seed python -m neurodb.synthetic --orders $(ORDERS) --seed $(SEED)
benchmark:
	python3 infra/benchmark.py
lab-browser:
	node apps/web/lab-checks.mjs

.PHONY: research research-audit
RESEARCH_PYTHON ?= .venv-research/bin/python
research:
	$(RESEARCH_PYTHON) -m experiments.freeze
	$(RESEARCH_PYTHON) -m experiments.controls
	$(RESEARCH_PYTHON) -m experiments.check_postgres --all-seeds
	$(RESEARCH_PYTHON) -m experiments.measure
	$(MAKE) research-audit

research-audit:
	$(RESEARCH_PYTHON) -m experiments.dashboard --all-seeds
	$(MAKE) web
	$(RESEARCH_PYTHON) -m experiments.evidence

.PHONY: runtime-grid train train-audit train-replay
runtime-grid:
	$(RESEARCH_PYTHON) -m experiments.runtime
train:
	$(RESEARCH_PYTHON) -m experiments.leakage
	$(RESEARCH_PYTHON) -m experiments.train
	$(RESEARCH_PYTHON) -m experiments.publish
	$(MAKE) research-audit
train-audit:
	$(RESEARCH_PYTHON) -m experiments.publish
	$(MAKE) research-audit
train-replay:
	$(RESEARCH_PYTHON) -m experiments.replay

.PHONY: real-grid salt
real-grid:
	$(RESEARCH_PYTHON) -m experiments.real_runtime
salt:
	$(RESEARCH_PYTHON) -m experiments.salt
	$(RESEARCH_PYTHON) -m experiments.real_runtime --source salt
	$(MAKE) train

.PHONY: graph graph-check graph-audit graph-replay
graph-check:
	$(RESEARCH_PYTHON) -m unittest discover -s tests -p test_graph_slices.py -v
	$(RESEARCH_PYTHON) -m unittest -v experiments.test_graph_model
	$(RESEARCH_PYTHON) -m experiments.graph_inputs
graph:
	$(RESEARCH_PYTHON) -m experiments.graph_run
	$(RESEARCH_PYTHON) -m experiments.graph_report
	$(MAKE) graph-audit
	$(MAKE) research-audit
graph-audit:
	$(RESEARCH_PYTHON) -m experiments.graph_report --audit
	$(RESEARCH_PYTHON) -m experiments.graph_inference
graph-replay:
	$(RESEARCH_PYTHON) -m experiments.graph_run --replay

.PHONY: evaluate evidence
evaluate:
	$(RESEARCH_PYTHON) -m experiments.evaluate
	$(MAKE) evidence
evidence:
	$(RESEARCH_PYTHON) -m experiments.export
	$(MAKE) research-audit

.PHONY: release
release:
	python3 infra/release.py

.PHONY: explain
explain:
	$(RESEARCH_PYTHON) -m experiments.explain

.PHONY: upgrade-browser
upgrade-browser:
	node apps/web/upgrade-checks.mjs

.PHONY: csv-models
csv-models:
	$(RESEARCH_PYTHON) -m experiments.csv_models

.PHONY: csv-browser csv-samples
csv-browser:
	node apps/web/s16-checks.mjs
csv-samples:
	python3 -m apps.api.neurodb.csv_samples
