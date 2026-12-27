# Creator Dashboard

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.

## Proprietary source snapshot

This repository contains proprietary JAVA1KIND™ source code created by Devin B. Royal. Publication of this source does not grant a licence to use, copy, modify, distribute, or create derivative works, except where a separate licence file in this repository expressly grants those rights.

Repository visibility at publication: **public**.

### Included source components

- `.` — source component `portfolio-completion-20261211/10-DIGITAL-CREATOR-DASHBOARD` (33 files)

Runtime state, credentials, private keys, environment files, dependency directories, databases, logs, backups, and generated build caches were excluded from this snapshot.

---

## Project README

# J1K-DCB-010 — Digital Creator Business Dashboard

**JAVA1KIND™ Commercial Software Portfolio**
Copyright © 2026 Devin B. Royal. All Rights Reserved.

## Overview

A local-first Flask dashboard that turns Gumroad and Payhip sales CSV
exports into revenue analytics: gross/net revenue, marketplace fees,
per-product and per-marketplace breakdowns, monthly trend, expense
tracking, net profit, and break-even analysis. All analytics are derived
only from data you import — nothing is fetched from Gumroad or Payhip and
no marketplace figures are invented.

## Features (as implemented)

- **CSV import** — Gumroad and Payhip exports, by file upload or paste,
  with content-hash deduplication (re-importing the same file adds nothing;
  a different file's sales always import)
- **Analytics** — revenue summary, top products, by-product / by-marketplace
  breakdowns, monthly trend, JSON API at `/api/analytics`
- **Expenses & profit** — expense records, net profit and margin,
  break-even sales-per-month calculator
- **Export** — all sales back out as CSV (formula-injection neutralized)
- **Single-admin auth** — first-run setup creates the one administrator
  account; passwords are hashed, forms are CSRF-protected
- **Local-first storage** — SQLite under `~/.java1kind/dcb/` by default

## Limitations

- Import is CSV-only: there is no Gumroad/Payhip API connection or sync.
- Single administrator account; no multi-user roles.
- Refunds are not parsed from imports (refunded amount is always 0.00).
- Currency is treated as USD amounts as exported; no conversion.
- Runs on Flask's built-in server bound to 127.0.0.1 — put a real WSGI
  server and TLS in front before exposing it beyond your machine.

## Quick Start (no Docker required)

```bash
./install.sh   # creates ~/.java1kind/dcb/venv and installs requirements
./start.sh     # http://127.0.0.1:5010
./stop.sh
python -m pytest tests/ -v
```

Docker is optional and not required; the plain Python path above is the
supported run path.

## License

Proprietary — Copyright © 2026 Devin B. Royal. All Rights Reserved.

---

Created by Devin B. Royal

Copyright © 2026 Devin B. Royal. All Rights Reserved.
