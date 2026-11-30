# KiranaIQ — AI-Powered Kirana Purchase Intelligence & Invoice Automation

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111.0-009688.svg)](https://fastapi.tiangolo.com/)
[![Google Gemini Vision](https://img.shields.io/badge/Gemini_1.5_Flash-Vision_Multimodal-8E75B2.svg)](https://ai.google.dev/)
[![WhatsApp Cloud API](https://img.shields.io/badge/WhatsApp-Cloud_API_v19-25D366.svg)](https://developers.facebook.com/docs/whatsapp/cloud-api)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://www.docker.com/)
[![Tests Passing](https://img.shields.io/badge/tests-219_passed-brightgreen.svg)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

An enterprise-grade procurement intelligence platform and automated invoice processing workbench tailored specifically for Indian kirana store owners, wholesalers, and retail chains.

Built with **FastAPI, SQLite, Google Gemini 1.5 Flash Vision Multimodal OCR, and WhatsApp Cloud API (Option 2 Architecture)**.

KiranaIQ ingests crumpled paper bills, handwritten receipts, and distributor tax invoices via WhatsApp or direct drag-and-drop web upload, runs AI extraction and fuzzy catalog normalization, flags supplier price discrepancies against 30-day historical benchmarks, and generates 1-click WhatsApp rate negotiation notes in Hindi/Hinglish.

---

## 🌟 Key Features

### 📸 1. Multimodal AI Bill Scanning & Inspection Canvas
- **Gemini 1.5 Flash Vision:** High-accuracy extraction of messy Indian FMCG and Mandi receipts, distributor cash memos, and dot-matrix bills.
- **Smart Receipt Inspection Canvas:**
  - 🔍 **Interactive Zoom:** Smooth zoom from 40% to 400% via toolbar buttons or mouse wheel.
  - 🔄 **90° Rotation:** Rotate sideways or upside-down receipts with 1 click or shortcut (`Alt+R`).
  - 🌓 **High-Contrast Filter:** Instant thermal receipt enhancement (`contrast(180%) brightness(108%) grayscale(100%)`) to decipher faded dot-matrix printouts (`Alt+C`).
  - ✋ **Mouse Pan & Drag:** Freeform panning across high-resolution receipt images.
  - ⌨️ **Reviewer Keyboard Shortcuts:** `Ctrl+Enter` (Save & Approve), `Alt+A` (Accept All Suggestions), `Alt+R` (Rotate), `Alt+C` (Contrast Toggle).

### 🏷️ 2. Fuzzy SKU Matching & 1-Click Batch Acceptance
- **Intelligent Token & Pack Normalization:** Levenshtein and token-similarity matcher matches messy distributor line descriptions (e.g. `AASHIRV CHAKKI 10K`, `MDHR SUGAR 1KG`) to canonical store SKUs.
- **✨ Accept All AI Suggestions:** 1-click batch applicator that accepts all high-confidence (>75%) AI suggestions in one click, marks items verified, and recalculates financial reconciliation in real time.

### 💡 3. Inline Price Intelligence & WhatsApp Negotiation Generator
- **30-Day Historical Benchmark:** Instant line-by-line price discrepancy indicators showing when a distributor is charging more than a competitor for the identical item.
- **💬 1-Click WhatsApp Negotiation Generator:**
  - Automatically calculates price gaps, percentage savings, and historical benchmark suppliers.
  - Generates polite, persuasive commercial bargaining notes in **Hinglish** (recommended for Indian distributor communication) and formal **English**.
  - Direct WhatsApp Web/App deep-link (`api.whatsapp.com/send?text=...`) and 1-click clipboard copy.

### 🧪 4. Interactive Demo Playground & Live SSE Scan Stream
- **1-Click Test Invoices:** Don't have a grocery receipt handy? Test the complete workflow with pre-built sample invoices right from the upload modal:
  1. 🏢 **Metro FMCG Wholesale Tax Invoice** (Atta, Oil, Salt, Surf Excel + GST)
  2. 🌾 **APMC Mandi Cash Receipt** (Tur Dal 50kg, Chana Dal 30kg, Basmati Rice 25kg)
  3. 📦 **Distributor Dot-Matrix Billing Slip** (Parle-G, Maggi Noodles, Dettol Soap)
- **Real-Time Pipeline Progress:** Server-Sent Events (SSE) animated progress bar showing live steps from image verification to Gemini OCR, SKU catalog mapping, and tax balancing.

### 🖥️ 5. ChatGPT-Inspired Collapsible Sidebar UX
- **Desktop Dynamic Collapsing:** Collapses from 260px down to a sleek 68px icon-only rail with floating hover tooltips.
- **Zero-Flash State Persistence:** User preference saved in `localStorage` with synchronous pre-paint script to prevent layout jumps.
- **Responsive Mobile Drawer:** Slides smoothly off-canvas on screens < 768px with touch backdrop blur and background scroll-lock.

### 🔒 6. Enterprise Security & Clean Single-Admin Bootstrap
- **Single-Admin Local Setup:** Dedicated first-time setup page (`/ui/setup`), permanently locking registration once initialized.
- **CSRF Token Guard:** Cryptographically signed CSRF validation on all form posts and state mutations.
- **IP & Session Rate Limiting:** Sliding-window rate limiters protecting authentication, file uploads, and background worker triggers.
- **Integer Paise Arithmetic:** Zero floating-point drift. All rate comparisons and balances computed in integer paise (`net_paise // units`).

---

## 🏗️ System Architecture & Workflow Pipeline

```
[Store / Wholesaler]
       │
       │  Sends bill image via WhatsApp (or Web UI Drag & Drop / Demo Playground)
       ▼
[Pipeline 1: Ingestion & Anti-Tamper Check]
   ├── Validates webhook challenge & signature (X-Hub-Signature-256)
   ├── Magic byte inspection (valid JPEG / PNG, <= 5 MiB)
   ├── Prevents duplicate invoices across Indian FY (Apr 1 - Mar 31)
   └── Inserts Bills table (status: QUEUED)
       │
       ▼
[Pipeline 2: Gemini 1.5 Flash Vision Multimodal OCR]
   ├── Picks oldest QUEUED bill -> status: SCANNING
   ├── Invokes Gemini Multimodal Vision API with strict JSON schema
   ├── Fuzzy SKU matcher calculates confidence scores against Product master
   └── Writes ReviewLines records -> status: PENDING_REVIEW
       │
       ▼
[Human Verification Workbench (KiranaIQ Web Workspace)]
   ├── Side-by-side inspection canvas (Zoom, Rotate, High-Contrast Receipt Filter)
   ├── 1-Click "Accept All AI Suggestions" (>75% match)
   ├── Adjusts received units (free / bonus pack normalization)
   ├── Inline Price Gap Benchmark badges & 1-Click WhatsApp Negotiation Generator
   └── Submits approval -> status: APPROVED (or REJECTED)
       │
       ▼
[Pipeline 3: Ledger Posting & Price Discrepancy Engine]
   ├── Validates 15 business rules (tax reconciliation, line counts, paise balancing)
   ├── Aggregates line items per SKU and writes to Purchases ledger
   ├── Runs 30-day rate lookback against all competitor suppliers
   └── If rate discrepancy >= 1 paisa and >= 2.0% -> generates Alert (status: PENDING)
       │
       ▼
[Pipeline 4: Automated WhatsApp Price Alert Dispatcher]
   ├── Outbox worker dispatches WhatsApp Cloud API template
   └── On wamid delivery receipt -> marks status: SENT
```

---

## ⚡ Quickstart Guide

### Option A: Local Run (Virtual Environment)

1. **Clone the repository:**
   ```bash
   git clone https://github.com/om-kulkarni1281/KiranaRate-AI.git
   cd KiranaRate-AI
   ```

2. **Create and activate Python virtual environment:**
   ```bash
   # Windows
   python -m venv .venv
   .venv\Scripts\activate

   # Linux / macOS
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment (`.env`):**
   ```env
   DATABASE_URL=sqlite:///./data/kirana_iq.db
   HOST=0.0.0.0
   PORT=8000
   MOCK_GEMINI=false
   MOCK_WHATSAPP=false
   GEMINI_API_KEY=your_gemini_api_key_here
   WHATSAPP_ACCESS_TOKEN=your_whatsapp_token_here
   WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id_here
   ```

5. **Start the application:**
   ```bash
   python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

6. **Open in browser:**
   - Setup Admin: [http://127.0.0.1:8000/ui/setup](http://127.0.0.1:8000/ui/setup)
   - Dashboard: [http://127.0.0.1:8000/ui/bills](http://127.0.0.1:8000/ui/bills)
   - API Docs: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

---

### Option B: Run with Docker & Docker Compose (Recommended)

1. **One-command containerized launch:**
   ```bash
   docker compose up --build
   ```

2. The container will build the optimized multi-stage Python 3.12 image, initialize database volumes under `./data`, and expose the service at `http://localhost:8000`.

---

## 🧪 Testing & Verification

The test suite includes **219 automated unit, integration, and security tests** covering:
- Account lifecycle, authentication, password hashing, and session management.
- Multi-supplier price comparison, 30-day arbitrage lookback, and alert triggers.
- WhatsApp Webhook signature validation and message deep-link generation.
- Math precision and integer paise arithmetic (`net_paise // units`).
- Smart inspection canvas, batch AI suggestions, sample playground, and responsive UI.

```bash
# Run all tests
pytest tests -q

# Run with verbose test names
pytest tests -v
```

---

## 📜 Indian Retail Accounting Standards Enforced

1. **Integer Paise Normalization:** 1 INR = 100 paise. Eliminates floating-point drift across bulk wholesale orders.
2. **Indian Financial Year Boundaries:** Prevents duplicate bills within the same April 1 – March 31 financial year.
3. **Bonus & Free Pack Arithmetic:** Retailer inputs actual `received_units`. If 10 boxes + 1 free box are purchased for ₹500, effective per-unit rate is properly normalized as `50000 // 11 = 4545 paise/unit`.
4. **GST Reconciliation:** Strict subtotal + CGST + SGST/IGST + round-off validation before posting to accounting ledger.

---

## 📄 License

Distributed under the **MIT License**. See `LICENSE` for more information.
