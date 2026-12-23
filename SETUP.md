# Setup (WSL)

Flow: discover + draft (Qwen) → you approve in the tracker → Gmail draft → you press Send → sync tracks replies, bounces, opt-outs.

Do not send this outreach through Resend: its acceptable use policy bans cold email.

## 1. Install (keep the repo in your Linux home, not /mnt/c)
    sudo apt update && sudo apt install -y python3-venv curl git
    curl -fsSL https://ollama.com/install.sh | sh
    ollama pull qwen3.5:9b        # low on RAM/VRAM: qwen3.5:4b, and set OLLAMA_MODEL
    cd ~/lead-tracking-automation
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env          # if you already have .env, copy the new keys into it

## 2. Gmail API (no app password needed)
1. console.cloud.google.com, signed in as your omnaslabs.com account: create a project under the omnaslabs.com organization.
2. Enable the Gmail API.
3. OAuth consent screen: audience **Internal**.
4. Credentials → OAuth client ID → **Desktop app** → download as `credentials.json` into the repo.
5. `python outreach.py auth`, then open the printed URL in your Windows browser.

## 3. Daily use
    python discover_and_enrich.py --query "HVAC in Astoria, NY" --limit 5
    uvicorn api:app --reload --port 8000     # terminal 1
    cd web && npm install && npm run dev     # terminal 2
Read each draft, fix anything untrue, set status to **approved**. Then:

    python outreach.py draft     # creates Gmail drafts
    python outreach.py sync      # records sends, replies, bounces, opt-outs
    python outreach.py send      # optional: send approved leads directly (not ones already drafted)

To redo old drafts with the new model: `python discover_and_enrich.py --enrich-existing --redraft --limit 20`

## 4. Schedule (PowerShell on Windows; replace YOUR_USER and check the distro name with `wsl -l`)
    schtasks /create /tn OmnasOutreach /sc weekly /d MON,TUE,WED,THU,FRI /st 09:00 /tr "wsl.exe -d Ubuntu -- /home/YOUR_USER/lead-tracking-automation/run_daily.sh"
Logs are in `logs/`. Add searches to `queries.txt`, one per line. The PC must be on and you must be logged in.

## Troubleshooting
If a run crashes while creating a draft or sending, that lead is left claimed so it can't be emailed twice.
Check Gmail's Drafts and Sent; if nothing is there:
`sqlite3 leadgen.db "DELETE FROM outreach WHERE lead_id=123 AND state IN ('creating','sending');"`
