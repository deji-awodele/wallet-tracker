#!/bin/bash
# Supervisor: restart ingestor forever with backoff.
cd "$(dirname "$0")/app" || exit 1
while true; do
  ../.venv/bin/python ingestor.py >> ../data/ingestor.log 2>&1
  echo "[supervisor] ingestor exited $(date -u +%FT%TZ), restarting in 5s" >> ../data/ingestor.log
  sleep 5
done
