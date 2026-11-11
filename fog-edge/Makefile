.PHONY: install test test-unit test-contract test-integration lint format type-check build build-multiarch clean help

PYTHON ?= python
PIP ?= pip
DOCKER ?= docker
IMAGE_NAME ?= ghcr.io/smart-surveillance/fog-edge
VERSION ?= 0.1.0

help:
	@echo "Commandes de développement Fog-Edge :"
	@echo "  make install           Installe les dépendances et outils de dev"
	@echo "  make test              Exécute l'ensemble des tests pytest avec couverture"
	@echo "  make test-unit         Exécute les tests unitaires"
	@echo "  make test-contract     Exécute les tests de contrat JSON Schema"
	@echo "  make lint              Vérifie le style et les erreurs (ruff, black)"
	@echo "  make format            Formate le code automatiquement"
	@echo "  make type-check        Vérifie le typage strict (mypy)"
	@echo "  make build             Construit l'image Docker locale"
	@echo "  make build-multiarch   Construit l'image multi-architecture amd64/arm64"

install:
	$(PIP) install -e ".[dev]"

test:
	pytest tests/ -v --cov=fog_edge --cov-report=term-missing --cov-report=html

test-unit:
	pytest tests/unit/ -v

test-contract:
	pytest tests/contract/ -v

test-integration:
	pytest tests/integration/ -v

lint:
	ruff check src/ tests/
	black --check src/ tests/

format:
	ruff check --fix src/ tests/
	black src/ tests/

type-check:
	mypy src/fog_edge/domain/ src/fog_edge/application/ --strict

build:
	$(DOCKER) build -t $(IMAGE_NAME):$(VERSION) -t $(IMAGE_NAME):latest .

build-multiarch:
	$(DOCKER) buildx build --platform linux/amd64,linux/arm64 \
		-t $(IMAGE_NAME):$(VERSION) \
		-t $(IMAGE_NAME):latest \
		--push .

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	find . -type f -name "*.py[co]" -delete
	rm -rf .pytest_cache .coverage htmlcov .mypy_cache .ruff_cache dist build *.egg-info
