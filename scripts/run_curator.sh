#!/bin/bash
# Medium Curator - Unix Shell Script
# Run via cron for daily automation
# Example crontab: 0 8 * * * /path/to/run_curator.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

# Activate virtual environment if exists
if [ -f "venv/bin/activate" ]; then
    source venv/bin/activate
fi

# Run curator
python3 src/main.py "$@"
