#!/bin/bash
# Switch the panel between baseball season and the sprite board. Run on the Pi as its user:
#   ~/spriteboard/deploy/season.sh offseason
#   ~/spriteboard/deploy/season.sh baseball
set -euo pipefail

CRON_TAG="mlb-led-scoreboard"   # the Pi user's crontab lines that start/stop the scoreboard

case "${1:-}" in
  offseason)
    # Comment out the scoreboard's evening start/stop so it can't take the panel back.
    crontab -l | sed -E "/^[^#].*${CRON_TAG}/s/^/#offseason# /" | crontab -
    sudo systemctl disable --now mlb-led-scoreboard
    sudo systemctl enable --now spriteboard
    ;;
  baseball)
    sudo systemctl disable --now spriteboard
    sudo systemctl enable mlb-led-scoreboard
    crontab -l | sed -E 's/^#offseason# //' | crontab -
    # Start now if we're inside the scoreboard's 16:00-21:30 window.
    now=$(date +%H%M)
    if [ "$now" -ge 1600 ] && [ "$now" -lt 2130 ]; then
      sudo systemctl start mlb-led-scoreboard
    fi
    ;;
  *)
    echo "usage: $0 offseason|baseball" >&2
    exit 2
    ;;
esac

echo "--- services"
systemctl is-active spriteboard mlb-led-scoreboard || true
echo "--- crontab"
crontab -l
