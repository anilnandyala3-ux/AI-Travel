# VoyageAI — Intelligent Multi-Agent Travel Planner

VoyageAI is a React dashboard backed by a Python FastAPI service and a shared-state LangGraph workflow. Four specialist agents create destination, hotel, budget, and itinerary results; a coordinator validates and combines them. The application runs in offline demo mode without API credentials.

## What it includes

- **Destination Agent:** preference-aware attractions and activity suggestions.
- **Hotel Agent:** optional Google Places business listings; otherwise clearly labeled demo accommodation tiers. Rates are always estimates and availability is never claimed.
- **Budget Agent:** deterministic INR category estimates and a budget-limit check.
- **Itinerary Agent:** a paced, date-aware day-by-day outline.
- **Coordinator Agent:** checks agent outputs, reconciles budget arithmetic, and assembles the final plan.
- **React dashboard:** responsive planner form, expense chart, day-by-day itinerary, accommodation cards, agent notes, interactive map, PDF download, and SQLite history.
- **Security controls:** account registration/login, bcrypt password hashes, encrypted account emails and travel plans, owner-scoped history, explicit storage consent, CSRF-protected sessions, and a centralized prompt guard.
- Offline destination examples for Jaipur, Goa, Manali, Delhi, and Kerala. Custom demo destinations are marked illustrative and must be checked locally.

The app does **not** make bookings, retrieve room availability, or verify hotel prices. Google Places listing data is separate from the application's estimated accommodation rates.

## Requirements

- Python 3.10 or later (Python 3.12 recommended)
- Node.js LTS and npm
- VS Code (Python and JavaScript/TypeScript extensions recommended)
- Internet access is optional for demo mode. A Groq API key enables AI-generated destination and itinerary text. A Google Maps Platform API key with Places and Geocoding enabled is optional for live listing/geocoding lookups.

## Installation

Open the `AI_Travel_Planner` folder in VS Code, then open a PowerShell terminal in that folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
Set-Location frontend
npm install
Set-Location ..
```

Install Node.js LTS from [nodejs.org](https://nodejs.org/) if `node --version` or `npm --version` is not recognized. If PowerShell prevents environment activation, either allow it for the current terminal with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` or call the environment executable directly.

## Configure encryption and API keys

The application requires a persistent Fernet key to encrypt account email addresses and saved plans, even when running in offline demo mode. Generate one locally:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copy the output into your local `.env` as `DATA_ENCRYPTION_KEY`. Keep a secure backup of this key: losing it makes encrypted account and plan data unrecoverable. Do not put generated keys in `.env.example`, source code, or chat.

Edit `.env` (not `.env.example`):

```dotenv
APP_ENV=development
DATA_ENCRYPTION_KEY=your_generated_fernet_key
ADMIN_EMAILS=your-email@example.com
SESSION_TTL_SECONDS=28800
SECURE_COOKIES=false
FORCE_HTTPS=false
LLM_PROVIDER=groq
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile
GOOGLE_MAPS_API_KEY=
DATABASE_PATH=instance/travel.db
```

Groq and Google Maps keys are optional; leave them empty for offline demo mode. Restart the backend after changing `.env`. Never commit `.env` or share API keys. Any Groq credentials previously pasted into chat should be revoked at Groq and removed from local configuration; only add a newly issued key privately to `.env`. Replace `your-email@example.com` in `ADMIN_EMAILS` with the address you control before registering if you need an Admin account. `ADMIN_EMAILS` is a comma-separated allowlist; only those addresses receive the Admin role when registering. Public registration cannot select a role.

The authentication credential is an HttpOnly session cookie; CSRF tokens are held in app memory and required for unsafe requests. Plan creation is not persisted unless the user checks the explicit encrypted-history consent box. A plan created without consent remains available for the current page session, including PDF export; map lookup sends place names to the selected map provider only after the user requests it.

### Production deployment

Terminate TLS at a trusted HTTPS reverse proxy and do not expose the Uvicorn port directly to the internet. Configure the proxy to forward the HTTPS scheme only from trusted proxy addresses. Set `APP_ENV=production`, `SECURE_COOKIES=true`, `FORCE_HTTPS=true`, and `CORS_ORIGINS` to the exact HTTPS frontend origin(s). The app then marks session cookies `Secure`, redirects HTTP requests, and adds HSTS on HTTPS responses. Use a secret manager or protected environment variables for encryption and provider keys; do not use development settings in production.

Existing plaintext travel-plan databases are migrated transactionally: plan payloads are encrypted, old plaintext columns are removed, and legacy rows remain unassigned until an administrator explicitly claims them. Admins can inspect the unassigned count at `GET /api/admin/legacy-history` and claim those rows with a CSRF-protected `POST /api/admin/legacy-history/claim` body of `{"confirmation": true}`. Until claimed, no user can read them.

The prompt guard rejects common instruction-override and credential-shaped input, wraps all model context as bounded untrusted JSON, scopes each agent's state, and validates model output against Pydantic schemas. No agent has executable tools; booking, payment, SQL, and shell operations are not available. These are defense-in-depth controls, not a guarantee that an LLM can never produce unsafe text. Review providers and privacy requirements before sending trip details to external LLM or map services.

## Run from VS Code

1. Select the `.venv` interpreter: press **Ctrl+Shift+P**, choose **Python: Select Interpreter**, then choose `AI_Travel_Planner\.venv`.
2. Open **Terminal → New Terminal** and confirm the current directory is `AI_Travel_Planner`.
3. Start the Python API in the first terminal:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn api:app --reload --host 127.0.0.1 --port 8000
   ```

4. Open another terminal in `AI_Travel_Planner\frontend` and start Vite:

   ```powershell
   npm run dev
   ```

5. Open the Vite URL printed in the terminal (usually `http://127.0.0.1:5173`). Vite proxies `/api` requests to FastAPI on port 8000.
6. Register or sign in. To create a persisted history item, select **Save this plan in my encrypted travel history**; otherwise, the plan is not stored.
7. Fill in the destination, dates, party size, budget, and preferences, then choose **Create my travel plan**. The map performs geocoding only after you choose to load locations.

FastAPI initializes SQLite automatically at `instance/travel.db`. Change `DATABASE_PATH` in `.env` to select another location.

## Production build

Build the React application:

```powershell
Set-Location frontend
npm run build
Set-Location ..
```

Then run FastAPI from the project directory:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api:app --host 127.0.0.1 --port 8000
```

When `frontend\dist` exists, FastAPI serves the built dashboard and API from port 8000. During development, run Vite and FastAPI separately as above.

## Demo plan

With no API keys, choose **Mumbai → Jaipur**, select a three-day range, two travelers, train transport, and a standard stay. The five agents produce an illustrative Jaipur itinerary, estimated category totals, three accommodation-tier examples, and a coordinator budget check. Demo stay names are categories rather than real hotel listings; confirm attraction details and opening hours before travel.

An example plan payload is included at [`sample_travel_plan.json`](./sample_travel_plan.json).

## API endpoints

- `GET /api/health` — safe integration status
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`, `POST /api/auth/logout` — account and session management
- `GET /api/plans` — authenticated user's saved plan summaries
- `POST /api/plans` — validate input and run the agent graph; persistence requires explicit consent
- `GET /api/plans/{id}`, `GET /api/plans/{id}/pdf`, `POST /api/plans/{id}/map` — owner-scoped plan operations
- `POST /api/plans/pdf`, `POST /api/maps/preview` — export or map a non-persisted plan without saving it
- `DELETE /api/me/history` — permanently delete the authenticated user's history; requires CSRF and explicit confirmation
- `GET /api/admin/users`, `GET /api/admin/legacy-history`, `POST /api/admin/legacy-history/claim` — Admin-only routes

Interactive API documentation is available at `http://127.0.0.1:8000/docs`.

## Tests

Backend unit and API tests:

```powershell
python -m pytest -q
```

Frontend production build:

```powershell
Set-Location frontend
npm run build
```

The tests do not call Groq, Google Places, or a geocoding service.

## Project layout

```text
AI_Travel_Planner/
├── agents/                 # Four specialists, coordinator, shared helpers
├── database/               # SQLite auth, migrations, encrypted plan persistence
├── frontend/               # React, Vite, responsive dashboard
├── orchestrator/           # Pydantic schemas and LangGraph workflow
├── security/               # Authentication, encryption, prompt/tool policies
├── services/               # LLM, map, and optional hotel listing integrations
├── tests/                  # Offline workflow and API tests
├── utils/                  # Budget calculations and PDF generation
├── api.py                  # FastAPI endpoints
├── config.py               # Environment configuration
├── requirements.txt
├── .env.example
└── sample_travel_plan.json
```

## Data and provider notes

- All budgets are INR planning estimates. Travel, lodging, meals, sightseeing, taxes, and seasonal costs can differ from actual prices.
- A Google Places result verifies only listing fields returned by Google. No booking inventory or hotel rates are requested or implied.
- Map markers are drawn only when a configured provider geocodes a place. Unresolved locations are listed rather than assigned invented coordinates.
- Plans and history are stored locally in SQLite. Avoid putting private information into prompts if the machine or database is shared.
# AI-Travel
