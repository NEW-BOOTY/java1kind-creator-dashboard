#!/usr/bin/env bash
# Copyright © Devin B. Royal. All Rights Reserved.
# Digital Creator Business Dashboard — Installation Script
# Product ID: J1K-DCB-010
set -euo pipefail
PRODUCT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${HOME}/.java1kind/dcb"
mkdir -p "$DATA_DIR/logs" "$DATA_DIR/backups" "$DATA_DIR/data"
cd "$PRODUCT_DIR"
python3 -m venv "$DATA_DIR/venv" 2>/dev/null || true
"$DATA_DIR/venv/bin/pip" install -q --upgrade pip
"$DATA_DIR/venv/bin/pip" install -q -r requirements.txt
echo "Digital Creator Business Dashboard installed successfully."
echo "Run ./start.sh to launch."
# Copyright © Devin B. Royal. All Rights Reserved.
