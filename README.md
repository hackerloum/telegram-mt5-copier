# Telegram to MT5 Copier

Professional landing page and Windows desktop MVP for a Telegram to MetaTrader 5 signal copier.

## Website

The landing page is a TypeScript app:

- `src/main.ts`
- `styles.css`
- `assets/telegram-mt5-copier-hero.png`

## Vercel Hosting

Recommended Vercel import settings:

- Framework Preset: `Vite`
- Root Directory: `./`
- Build Command: `npm run build`
- Output Directory: `dist`

The repository includes `vercel.json` for clean URLs and long-lived asset caching. It also includes `.vercelignore` so the desktop app source is not uploaded as part of the static website deployment.

## Desktop App

The Windows desktop copier lives in `telegram_mt5_desktop/`. See `telegram_mt5_desktop/README.md` for setup, MT5 connection, Telegram API credentials, supported signal formats, and demo-first testing guidance.
