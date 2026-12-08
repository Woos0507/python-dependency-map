#!/bin/bash
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/streamlit ]; then
    python3 -m venv .venv
fi
if ! cmp -s requirements.txt .venv/installed-requirements.txt; then
    .venv/bin/python -m pip install -r requirements.txt
    cp requirements.txt .venv/installed-requirements.txt
fi
exec .venv/bin/python -m streamlit run app.py --server.address localhost --browser.gatherUsageStats false
