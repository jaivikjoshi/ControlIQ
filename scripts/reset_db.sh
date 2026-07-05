#!/usr/bin/env bash
# reset_db.sh — drop all data and re-apply migrations
set -euo pipefail

echo "WARNING: This will DELETE all telemetry data. Ctrl-C within 5s to abort."
sleep 5

docker compose exec timescaledb psql -U controliq -d controliq -c "
  DROP SCHEMA public CASCADE;
  CREATE SCHEMA public;
  GRANT ALL ON SCHEMA public TO controliq;
"

for f in migrations/001_initial_schema.sql migrations/002_timescale_hypertables.sql migrations/003_anomaly_tables.sql; do
  echo "Applying $f..."
  docker compose exec -T timescaledb psql -U controliq -d controliq < "$f"
done

docker compose exec redis redis-cli FLUSHALL

echo "DB reset complete."
