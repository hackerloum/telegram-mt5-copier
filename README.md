# Telegram to MT5 Copier

Professional landing page and Windows desktop MVP for a Telegram to MetaTrader 5 signal copier.

## Website

The landing page is a static site at the repository root:

- `index.html`
- `styles.css`
- `script.js`
- `assets/telegram-mt5-copier-hero.png`

## Vercel Hosting

Recommended Vercel import settings:

- Framework Preset: `Other`
- Root Directory: `./`
- Build Command: leave empty
- Output Directory: leave empty

The repository includes `vercel.json` for clean URLs and long-lived asset caching. It also includes `.vercelignore` so the desktop app source is not uploaded as part of the static website deployment.

## Desktop App

The Windows desktop copier lives in `telegram_mt5_desktop/`. See `telegram_mt5_desktop/README.md` for setup, MT5 connection, Telegram API credentials, supported signal formats, and demo-first testing guidance.
