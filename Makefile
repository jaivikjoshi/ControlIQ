.PHONY: help up down build logs seed benchmark test reset clean

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

up: ## Start all infrastructure + services
	cp -n .env.example .env 2>/dev/null || true
	docker compose up -d timescaledb redis mosquitto otel-collector prometheus grafana ingestion analytics api
	@echo "Waiting for services to be healthy..."
	@sleep 5
	@echo "Stack ready. API: http://localhost:8000  Grafana: http://localhost:3001  Prometheus: http://localhost:9090"

down: ## Stop all services
	docker compose down

build: ## Build all service images
	docker compose build

logs: ## Tail logs for all services
	docker compose logs -f

seed: ## Generate 1M+ synthetic events (runs generator for ~2000s at 50 drones/10Hz)
	GENERATOR_DRONES=50 GENERATOR_RATE_HZ=10 GENERATOR_DURATION_S=2100 docker compose --profile generate up generator
	@echo "Seed complete. Check DB row count with: make count"

seed-fast: ## Quick 100k event seed for development
	GENERATOR_DRONES=20 GENERATOR_RATE_HZ=10 GENERATOR_DURATION_S=500 docker compose --profile generate up generator

count: ## Show event count in DB
	docker compose exec timescaledb psql -U controliq -d controliq -c "SELECT COUNT(*) AS total_events FROM telemetry_events;"

benchmark: ## Run k6 load test against the API
	@which k6 > /dev/null 2>&1 || (echo "Install k6: brew install k6" && exit 1)
	k6 run scripts/benchmark.js --out json=docs/benchmark-results.json
	@echo "Results saved to docs/benchmark-results.json"

test: ## Run all unit + integration tests
	cd generator && python -m pytest tests/ -v
	cd ingestion && python -m pytest tests/ -v
	cd analytics && python -m pytest tests/ -v
	cd api && python -m pytest tests/ -v

reset: ## Drop and recreate DB, clear Redis
	docker compose exec timescaledb psql -U controliq -d controliq -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
	docker compose exec timescaledb psql -U controliq -d controliq -f /docker-entrypoint-initdb.d/001_initial_schema.sql
	docker compose exec timescaledb psql -U controliq -d controliq -f /docker-entrypoint-initdb.d/002_timescale_hypertables.sql
	docker compose exec timescaledb psql -U controliq -d controliq -f /docker-entrypoint-initdb.d/003_anomaly_tables.sql
	docker compose exec redis redis-cli FLUSHALL
	@echo "DB and cache reset."

frontend: ## Start React dashboard
	docker compose --profile frontend up dashboard

clean: ## Remove containers, volumes, images
	docker compose down -v --rmi local
