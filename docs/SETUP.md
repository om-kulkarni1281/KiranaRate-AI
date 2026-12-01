# Local Setup & Developer Guide

Follow these steps to clone, configure, migrate, run, and verify KiranaIQ V2 from a clean machine.

---

## 1. Prerequisites

- **Python:** `3.12+` (verified on Python `3.14.4`)
- **Node.js & npm:** Node `20+` / npm `10+` (verified on Node `24.15.0` / npm `11.12.1`)
- **Git**

---

## 2. Clone & Configure Environment

```bash
git clone https://github.com/om-kulkarni1281/KiranaRate-AI.git
cd "KiranaRate-AI"   # or your cloned directory name

cp .env.example .env
```

For local offline evaluation, `.env.example` defaults work out of the box (`AI_PROVIDER=mock`, `NOTIFICATION_PROVIDER=mock`).  
To enable real Gemini extraction or Telegram delivery, edit `.env` per [ENVIRONMENT.md](ENVIRONMENT.md).

---

## 3. Install Backend Dependencies & Run Migrations

### Linux / macOS
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r backend/requirements.txt

cd backend
alembic upgrade head
alembic current   # Expect: ced6f2a0b72f (head)
```

### Windows PowerShell
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r backend\requirements.txt

cd backend
alembic upgrade head
alembic current   # Expect: ced6f2a0b72f (head)
```

---

## 4. Install Frontend Dependencies

```bash
cd frontend
npm ci
```

---

## 5. Start Development Servers

Run backend and frontend in separate terminals:

**Terminal 1 — FastAPI Backend (`:8000`):**
```bash
cd backend
# Ensure virtualenv is activated
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — React / Vite Frontend (`:5173`):**
```bash
cd frontend
npm run dev
```

Vite proxies `/api/*`, `/health`, and `/ready` to `http://127.0.0.1:8000` automatically (`frontend/vite.config.ts`).

---

## 6. Create the Initial Administrator Account

1. Open `http://localhost:5173`.
2. Because the `users` table starts empty, the app routes automatically to `/setup`.
3. Create the store owner account (username 3–32 chars, valid email, password >= 8 chars with uppercase, lowercase, and digit).
4. Once `/auth/setup` returns HTTP `201`, subsequent calls to `/auth/setup` fail closed with HTTP `403`, and you can sign in at `/login`.

---

## 7. Verify Tests & Build

```bash
# Backend unit, integration, security & E2E tests (36 tests)
cd backend
pytest -v

# Frontend tests (6 files, 17 tests), TypeScript check & production build
cd ../frontend
npm test
npm run build
```
