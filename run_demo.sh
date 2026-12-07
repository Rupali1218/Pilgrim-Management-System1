#!/usr/bin/env bash
# One command to set up and start the project (Mac / Linux).
set -e
cd "$(dirname "$0")"
[ -d venv ] || python3 -m venv venv
source venv/bin/activate
pip install -q -r requirements.txt
python manage.py migrate
python manage.py seed_demo
echo ""
echo "Open http://127.0.0.1:8000/  (Log in at top right: ramesh / staff1 / admin, password demo12345)"
python manage.py runserver
