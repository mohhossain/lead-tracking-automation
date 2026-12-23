#!/usr/bin/env bash
cd "$(dirname "$(readlink -f "$0")")"
source .venv/bin/activate
python outreach.py send
