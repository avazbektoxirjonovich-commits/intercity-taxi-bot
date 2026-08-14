# Intercity Taxi Bot

**A three-bot Telegram ride-hailing platform for intercity travel (Namangan ⇄ Tashkent), with live HMAC-signed GPS tracking and a Mini App.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Aiogram](https://img.shields.io/badge/Aiogram-3.13-2CA5E0)
![FastAPI](https://img.shields.io/badge/FastAPI-WebApp-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-async-003B57?logo=sqlite&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-blue)

[English](README.md) | [O'zbek](README.uz.md)

> **Status:** documentation and security hardening prepared; publish pending credential rotation (see [Security](#security)).

## Description

Three coordinated Telegram bots — passenger, driver, and admin — plus a browser-based Mini App, covering trip search, booking, and cargo delivery between cities. Drivers' live location is tracked via HMAC-signed GPS updates and shown to passengers through a FastAPI + WebSocket backend.

## Demo

![Demo](docs/gifs/demo.gif)

Captured from the real, running Mini App (FastAPI webapp, `uvicorn app.webapp.server:app`), opened directly in a browser rather than inside Telegram. **The three Telegram bots' own chat flows (passenger request, driver acceptance, admin panel) are not shown here** — that interaction happens inside Telegram's own client app, which cannot be screenshotted by an automated agent. Video: not captured — no screen-recording tooling available in this environment.

## Screenshots

| Feature | Preview |
|---|---|
| City search (passenger flow) | ![Search](docs/screenshots/01-miniapp-search.png) |
| Map picker | ![Map picker](docs/screenshots/02-miniapp-map-picker.png) |
| Live tracking | ![Tracking](docs/screenshots/03-miniapp-tracking.png) |
| Driver schedule (city step) | ![Driver schedule](docs/screenshots/04-miniapp-driver-schedule.png) |
| Cargo/parcel flow | ![Cargo](docs/screenshots/05-miniapp-cargo.png) |

The tracking page's "link invalid or expired" message and the map picker's empty search state are genuine — no live trip/token existed when these were captured.

## Features

- Separate passenger, driver, and admin bots, each with its own token and role-specific flows
- Trip search and booking, with a claim system so only one driver acts on a lead
- Cargo/parcel sending alongside passenger rides (`handlers/cargo`)
- Live GPS tracking over WebSocket, location payloads signed with HMAC
- A Mini App (WebApp) for map-based booking and tracking
- Group-chat travel-intent detection ("Toshkentga ketaman") via keyword matching, optionally upgraded to Claude for better accuracy, with multi-group trip broadcasting
- Driver rating, trip history, admin support/driver-management panel
- Scheduled jobs (APScheduler) for trip-cooldown and booking-expiry logic

## Architecture

See [docs/architecture/system-architecture.svg](docs/architecture/system-architecture.svg).

```
Passenger bot ──┐
Driver bot ─────┼──► aiogram Dispatcher ──► Repositories ──► SQLite (async, SQLAlchemy)
Admin bot ──────┘            │
                              ▼
                     FastAPI WebApp (Mini App)
                              │
                    WebSocket ── live GPS (HMAC-signed)
```

## AI/ML Pipeline

Optional only — the core booking flow does not depend on it:

```
Group message
    ↓
Keyword match (free, default)
    ↓ (if ANTHROPIC_API_KEY is set)
Claude API — improved intent detection on unusual phrasing
    ↓
Matching driver notified, claim system prevents duplicate action
```

## Tech Stack

| Layer | Technology |
|---|---|
| Bot framework | aiogram 3.13 (async) |
| WebApp backend | FastAPI + Uvicorn, WebSockets |
| Database | SQLite via SQLAlchemy 2.0 (async) + aiosqlite |
| Scheduling | APScheduler |
| AI (optional) | Anthropic Claude API |
| Config | pydantic-settings, python-dotenv |
| Deployment | Docker, Render.com |

## Database

SQLite, accessed asynchronously through SQLAlchemy 2.0 and `aiosqlite`. Schema covers users, trips, bookings, driver profiles, group leads, and trip-group message tracking (`app/database/models.py`, `app/repositories/*`).

## Testing

No automated tests currently exist for this project. **Recommended before publishing:** add coverage for the booking claim logic and the trip-cooldown/expiry scheduler, since both have already had timezone bugs fixed once (see commit history).

## Security

- **Action required before this repository can be published:** three live Telegram bot tokens, a `GEO_HMAC_SECRET`, and a Yandex Maps API key are currently exposed in the local `.env` file. These must be rotated (new tokens via @BotFather, new key via Yandex Developer Console) before any push — see the project owner's rotation checklist.
- `.env`, `*.db` (+ `.db.bak-*`), `*.log`, and `.venv_win/` are git-ignored; `.env.example` ships with placeholder values only.
- Location updates are authenticated via HMAC signing (`GEO_HMAC_SECRET`) so tracking data cannot be spoofed by a third party.

## Deployment

Dockerfile + `docker-compose.yml` for local/self-hosted runs; `render.yaml` for Render.com, including a persistent disk so the SQLite database survives redeploys.

## Installation

```bash
git clone <this-repository>
cd taxi_bot
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # fill in your own bot tokens and keys
python -m app.bot
```

## Environment Variables

See [`.env.example`](.env.example) for the full list and inline documentation of each variable. `ANTHROPIC_API_KEY` is optional; every other Telegram/Yandex/HMAC value is required for the bots to function.

## Project Structure

```
taxi_bot/
├── app/
│   ├── bot.py             # dispatcher wiring, all three bots
│   ├── database/          # SQLAlchemy models
│   ├── handlers/          # admin/ cargo/ driver/ passenger/
│   ├── keyboards/  locales/  middlewares/
│   ├── repositories/      # data access
│   ├── scheduler/         # APScheduler jobs
│   ├── services/          # group intent detection, announcements
│   └── webapp/            # FastAPI Mini App backend + WebSocket
├── Dockerfile
├── docker-compose.yml
├── render.yaml
└── requirements.txt
```

## Roadmap

- [ ] Rotate all exposed credentials, then publish
- [ ] Add automated tests for booking and scheduling logic
- [ ] Capture real screenshots/GIF/video

## License

MIT — see [LICENSE](LICENSE).
