.PHONY: up down build test lint kind-up help

up: ## Start local stack (detached)
	docker compose up -d --build

down: ## Stop local stack
	docker compose down

build: ## Build all images
	docker compose build

test: ## Run all tests
	cd cloud-api && pytest
	cd fog-detector && pytest

lint: ## Run pre-commit on all files
	pre-commit run --all-files

kind-up: ## Create local Kind cluster
	kind create cluster --config deploy/kind/kind-config.yaml

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'
