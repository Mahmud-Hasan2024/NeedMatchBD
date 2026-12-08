#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is required. Install it first: sudo apt install python3 python3-venv python3-pip"
  exit 1
fi

python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. You can add SSLCOMMERZ sandbox keys later."
fi

python manage.py migrate
python manage.py check

echo
echo "Setup complete. Create an admin account with:"
echo "  source .venv/bin/activate && python manage.py createsuperuser"
echo "Then start the website with:"
echo "  source .venv/bin/activate && python manage.py runserver"
