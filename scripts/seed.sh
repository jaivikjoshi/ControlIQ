#!/usr/bin/env bash
# seed.sh — generates 1M+ synthetic drone telemetry events
# Usage: ./scripts/seed.sh [--fast]
set -euo pipefail

FAST=${1:-""}
if [[ "$FAST" == "--fast" ]]; then
  DRONES=20
  RATE=10
  DURATION=500      # ~100k events
  LABEL="100k (fast)"
else
  DRONES=50
  RATE=10
  DURATION=2100     # ~1.05M events
  LABEL="1M+"
fi

ESTIMATED=$(echo "$DRONES * $RATE * $DURATION" | bc)
echo "========================================================"
echo " ControlIQ Event Seed"
echo " Target: ~$LABEL events ($DRONES drones × ${RATE}Hz × ${DURATION}s)"
echo "========================================================"
echo ""
echo "Starting generator container..."

docker compose --profile generate run --rm \
  -e GENERATOR_DRONES="$DRONES" \
  -e GENERATOR_RATE_HZ="$RATE" \
  -e GENERATOR_DURATION_S="$DURATION" \
  generator

echo ""
echo "Seed complete. Checking DB row count..."
sleep 3
docker compose exec timescaledb psql -U controliq -d controliq \
  -c "SELECT COUNT(*) AS total_events, COUNT(DISTINCT drone_id) AS drones FROM telemetry_events;"
echo ""
echo "Done."
