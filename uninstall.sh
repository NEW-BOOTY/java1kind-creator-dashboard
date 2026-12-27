#!/usr/bin/env bash
# Copyright © Devin B. Royal. All Rights Reserved.
DATA_DIR="${HOME}/.java1kind/dcb"
read -r -p "Remove all Digital Creator Business Dashboard data and virtual environment? [y/N] " confirm
if [[ "$confirm" =~ ^[Yy]$ ]]; then
  ./stop.sh 2>/dev/null || true
  rm -rf "$DATA_DIR"
  echo "Digital Creator Business Dashboard uninstalled."
fi
# Copyright © Devin B. Royal. All Rights Reserved.
