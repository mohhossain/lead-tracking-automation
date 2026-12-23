#!/usr/bin/env bash
# Discover + draft with Qwen, sync Gmail, then create drafts for approved leads.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
mkdir -p logs
exec >>"logs/$(date +%F).log" 2>&1
exec 9>.run.lock
flock -n 9 || { echo "already running"; exit 0; }
echo "== $(date) =="
source .venv/bin/activate

# Give Ollama time to start when WSL has only just booted.
curl -sf --retry 10 --retry-delay 3 --retry-connrefused -o /dev/null http://localhost:11434/api/tags || echo "Ollama not reachable"

python outreach.py sync

# One Google Places query per line in queries.txt, e.g. "HVAC in Astoria, NY"
if [[ -f queries.txt ]]; then
  while IFS= read -r q || [[ -n "$q" ]]; do
    q="${q%$'\r'}"
    [[ -z "$q" || "$q" == \#* ]] && continue
    python discover_and_enrich.py --query "$q" --limit 20 </dev/null || echo "discovery failed: $q"
  done < queries.txt
fi

# New targets picked by Qwen.
python find_targets.py --searches 3 --limit 10 || echo "target search failed"

python outreach.py draft
python outreach.py status
