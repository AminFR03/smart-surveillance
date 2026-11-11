.PHONY: up down build test lint kind-up help

up: ## Démarrer la pile locale (détaché)
	docker compose up -d --build

down: ## Arrêter la pile locale
	docker compose down

build: ## Construire toutes les images Docker
	docker compose build

test: ## Lancer tous les tests unitaires
	cd cloud-api && python -m pytest tests/unit/ tests/contract/ -v
	cd fog-edge && .venv/Scripts/python -m pytest tests/unit/ tests/contract/ -v
	cd fog-hub && ..\fog-edge\.venv\Scripts\python -m pytest tests/unit/ -v

lint: ## Lancer pre-commit sur tous les fichiers
	pre-commit run --all-files

kind-up: ## Créer le cluster Kind local
	kind create cluster --config deploy/kind/kind-config.yaml

help: ## Afficher cette aide
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
