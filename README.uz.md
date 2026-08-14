# Intercity Taxi Bot

**Shaharlararo sayohat uchun (Namangan ⇄ Toshkent) uch botli Telegram taksi platformasi, HMAC-imzolangan jonli GPS kuzatuvi va Mini App bilan.**

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Aiogram](https://img.shields.io/badge/Aiogram-3.13-2CA5E0)
![FastAPI](https://img.shields.io/badge/FastAPI-WebApp-009688?logo=fastapi&logoColor=white)
![Litsenziya](https://img.shields.io/badge/litsenziya-MIT-blue)

[English](README.md) | [O'zbek](README.uz.md)

> **Holat:** hujjatlar va xavfsizlik tayyorlandi; nashr qilish sirlarni almashtirishni kutmoqda ([Xavfsizlik](#xavfsizlik) bo'limiga qarang).

## Tavsif

Uchta bog'langan Telegram bot — yo'lovchi, haydovchi, admin — va brauzer-asosidagi Mini App, shaharlar orasida sayohat qidirish, buyurtma va yuk yetkazishni qamrab oladi. Haydovchining jonli joylashuvi HMAC-imzolangan GPS yangilanishlar orqali kuzatiladi va FastAPI + WebSocket backend orqali yo'lovchiga ko'rsatiladi.

## Xususiyatlar

- Alohida yo'lovchi, haydovchi va admin botlari, har biri o'z tokeni va rolga xos oqimi bilan
- Faqat bitta haydovchi harakat qilishini ta'minlaydigan "claim" tizimi bilan sayohat qidirish va buyurtma
- Yo'lovchi safarlari bilan bir qatorda yuk/pochta jo'natish (`handlers/cargo`)
- WebSocket orqali jonli GPS kuzatuvi, joylashuv ma'lumotlari HMAC bilan imzolangan
- Xarita asosida buyurtma va kuzatuv uchun Mini App
- Guruh chatida sayohat niyatini aniqlash ("Toshkentga ketaman") — kalit so'z orqali, aniqroq natija uchun ixtiyoriy Claude bilan kuchaytirilgan, ko'p guruhga bir vaqtda e'lon
- Haydovchi reytingi, safar tarixi, admin uchun qo'llab-quvvatlash/haydovchi boshqaruv paneli
- Rejalashtirilgan vazifalar (APScheduler) — sayohat sovushi va buyurtma muddati tugashi uchun

## Arxitektura

[docs/architecture/system-architecture.svg](docs/architecture/system-architecture.svg) ga qarang.

```
Yo'lovchi boti ──┐
Haydovchi boti ──┼──► aiogram Dispatcher ──► Repositories ──► SQLite (async, SQLAlchemy)
Admin boti ──────┘            │
                               ▼
                      FastAPI WebApp (Mini App)
                               │
                     WebSocket ── jonli GPS (HMAC-imzolangan)
```

## AI/ML Quvuri

Faqat ixtiyoriy — asosiy buyurtma oqimi bunga bog'liq emas:

```
Guruh xabari
    ↓
Kalit so'z moslashtirish (bepul, standart)
    ↓ (ANTHROPIC_API_KEY belgilangan bo'lsa)
Claude API — g'ayrioddiy iboralarda yaxshiroq aniqlash
    ↓
Mos haydovchiga xabar, takroriy harakatning oldini oluvchi claim tizimi
```

## Texnologiyalar

| Qatlam | Texnologiya |
|---|---|
| Bot freymvork | aiogram 3.13 (async) |
| WebApp backend | FastAPI + Uvicorn, WebSockets |
| Baza | SQLite, SQLAlchemy 2.0 (async) + aiosqlite orqali |
| Rejalashtirish | APScheduler |
| AI (ixtiyoriy) | Anthropic Claude API |
| Konfiguratsiya | pydantic-settings, python-dotenv |
| Deploy | Docker, Render.com |

## Testlar

Hozircha bu loyiha uchun avtomatlashtirilgan testlar yo'q. **Nashrdan oldin tavsiya etiladi:** buyurtma claim logikasi va sayohat sovushi/muddat tugashi rejalashtiruvchisi uchun test qo'shish — ikkalasida ham avval vaqt zonasi xatosi tuzatilgan (commit tarixiga qarang).

## Xavfsizlik

- **Ushbu repo nashr qilinishidan oldin talab qilinadigan harakat:** hozirda lokal `.env` faylida uchta jonli Telegram bot tokeni, `GEO_HMAC_SECRET` va Yandex Maps API kaliti oshkor holda turibdi. Har qanday push'dan oldin bularning barchasi almashtirilishi shart (@BotFather orqali yangi tokenlar, Yandex Developer Console orqali yangi kalit).
- `.env`, `*.db` (+ `.db.bak-*`), `*.log`, va `.venv_win/` git tomonidan e'tiborga olinmaydi; `.env.example`'da faqat placeholder qiymatlar bor.
- Joylashuv yangilanishlari HMAC imzosi (`GEO_HMAC_SECRET`) orqali autentifikatsiya qilinadi, shuning uchun kuzatuv ma'lumotlarini uchinchi tomon soxtalashtira olmaydi.

## Deploy

Lokal/self-hosted ishga tushirish uchun Dockerfile + `docker-compose.yml`; Render.com uchun `render.yaml`, shu jumladan SQLite bazasi qayta deploy qilinganda ham saqlanishi uchun doimiy disk.

## O'rnatish

```bash
git clone <this-repository>
cd taxi_bot
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # o'z bot tokenlaringiz va kalitlaringiz bilan to'ldiring
python -m app.bot
```

## Loyiha strukturasi

```
taxi_bot/
├── app/
│   ├── bot.py             # dispatcher, uchala bot
│   ├── database/          # SQLAlchemy modellari
│   ├── handlers/          # admin/ cargo/ driver/ passenger/
│   ├── keyboards/  locales/  middlewares/
│   ├── repositories/      # ma'lumotlarga kirish
│   ├── scheduler/         # APScheduler vazifalari
│   ├── services/          # guruh niyatini aniqlash, e'lonlar
│   └── webapp/             # FastAPI Mini App backend + WebSocket
├── Dockerfile
├── docker-compose.yml
├── render.yaml
└── requirements.txt
```

## Roadmap

- [ ] Barcha oshkor bo'lgan kalitlarni almashtirish, so'ng nashr qilish
- [ ] Buyurtma va rejalashtirish logikasi uchun avtomatlashtirilgan testlar qo'shish
- [ ] Real skrinshot/GIF/video yozib olish

## Litsenziya

MIT — qarang [LICENSE](LICENSE).
