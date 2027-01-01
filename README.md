# DownStatusPK

**DownStatusPK** is an independent outage and service-status tracker for Pakistan. It helps visitors check whether popular Pakistani banks, mobile wallets, telecom/internet providers, electricity/gas utilities, government portals, e-commerce sites, education boards, and apps are working or facing issues.

## How it works

| Component | Purpose |
|---|---|
| **Blogger** (`downstatuspk-theme.xml`) | Public website UI (English + Urdu, Light/Dark mode) |
| **Firebase Realtime Database** (`firebase-rules.json`) | Live user reports, votes, comments, and hourly page views |
| **GitHub Actions** (`check.py`, `.github/workflows/check.yml`) | Automated website health check ~every 10 minutes, published to the `data` branch as `status.json` |
| **jsDelivr CDN** (`logos/`) | 100 optimized `128x128` PNG service logos |

## Project files

- `index.html` — Local preview of the site
- `downstatuspk-theme.xml` — Blogger theme XML
- `firebase-rules.json` — Firebase Realtime Database security rules
- `services.json` — Master catalog of 100 services (metadata, CDN logos, bilingual issues & Q&A)
- `websites.json` — List of 100 monitored URLs
- `check.py` — Automated website status checker
- `.github/workflows/check.yml` — GitHub Actions workflow (runs every 10 minutes)
- `logos/` — 100 standardized `128x128` PNG service logos
- `blogger-pages/` — Static HTML snippets for the 6 required Blogger pages (`About Us`, `How It Works`, `Contact Us`, `Privacy Policy`, `Terms`, `Disclaimer`)

## Disclaimer

DownStatusPK is independent and not affiliated with any company or government body listed here. Automated checks test public websites only—mobile apps, ATMs, OTP gateways, and internal payment systems may behave differently. Always verify with the official helpline.
