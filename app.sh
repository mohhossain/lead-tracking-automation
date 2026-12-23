#!/usr/bin/env bash
cd "$(dirname "$(readlink -f "$0")")"
source .venv/bin/activate
mkdir -p logs
trap 'trap - EXIT INT TERM HUP; kill 0' EXIT INT TERM HUP

curl -sf -o /dev/null http://localhost:8000/health || uvicorn api:app --port 8000 >logs/api.log 2>&1 &
curl -s -o /dev/null http://localhost:3001 || (cd web && npm run dev -- -p 3001 >../logs/web.log 2>&1) &
(sleep 8; explorer.exe "http://localhost:3001") &

today=$(date +%F)
if [[ "$(cat logs/last_run 2>/dev/null)" != "$today" ]]; then
  echo "Finding and drafting leads. This can take several minutes..."
  touch "logs/$today.log"
  tail -n 0 -f "logs/$today.log" & tailer=$!
  ./run_daily.sh && echo "$today" > logs/last_run || echo "A step failed; see the messages above."
  sleep 1; kill $tailer
else
  echo "Already searched today."
  python outreach.py draft
fi

echo "Watching for approved leads. Keep this window open."
while true; do
  python outreach.py draft | grep -v '^0 processed'
  sleep 60
done
