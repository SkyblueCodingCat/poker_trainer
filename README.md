# Poker Trainer AI

AI-customized training for 8-max NLHE live cash players. The product finds recurring decision leaks, schedules targeted drills, provides instant rule-based feedback, and uses cloud AI only for selected deep reviews and training-plan generation.

This repository now contains two clients sharing a versioned product API:

- A responsive installable PWA for the first 30–50 user validation cohort.
- A Flutter iOS/Android app with a local poker engine and offline storage.

Poker Trainer AI is a strategy trainer. It has no real-money play, prizes, casino links, PvP, screen reading, or real-time table assistance.

## Product loop

1. Play a 30-hand baseline.
2. Build a profile across 12 fixed leak categories.
3. Generate a seven-day targeted plan.
4. Train against local rule bots and constrained scenarios.
5. Get immediate template feedback; request cloud AI only on selected hands.
6. Retest and compare leak confidence and trend.

The launch format is bilingual English/Simplified Chinese 8-max NLHE, 150 BB by default with 100 BB drill support. All amounts are presented in BB.

## Implemented

### PWA validation client

- Mobile-responsive training-lab dashboard and installable manifest/service worker.
- Instant English/Simplified Chinese switching with a persisted browser preference and offline shell dictionaries.
- Baseline progress, leak profile, next recommended drill, seven-day plan and report view.
- Local rules-bot quick play with an all-rules default 8-max lineup.
- Anonymous installation identity, funnel events, simulated paywall and deep-review flow.
- Versioned offline shell cache with old-cache cleanup; `/api/*` and `/v1/*` are always network-only.
- Accessible in-app abandonment confirmation plus bounded, sanitized failure notices for table and cloud operations.

### Flutter app

- Riverpod state, `go_router` navigation, Dio cloud client and Drift/SQLite persistence.
- Pure Dart 8-max engine with legal actions, betting rounds, all-ins, side pots, showdown and serialization.
- Local rule bots, `CustomPainter` table and `AnimationController` state cues.
- Dashboard, baseline/targeted training, instant feedback, deep-review retry queue, reports and subscription screen.
- Native IAP query/purchase/restore wiring; production receipt verification intentionally remains disabled until store credentials exist.
- Optional Firebase Analytics/Crashlytics boot path, disabled until native Firebase configuration is supplied.

### FastAPI product API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/v1/config` | Quotas, versions, products, feature flags and leak catalog |
| `GET` | `/v1/dashboard` | Installation-wide profile, current plan and entitlement |
| `POST` | `/v1/director/plans` | Versioned seven-day plan with monthly quota |
| `POST` | `/v1/reviews` | Idempotent template/model review by installation + hand hash |
| `POST` | `/v1/template-feedback` | Free deterministic feedback |
| `POST` | `/v1/entitlements/verify` | Store entitlement boundary and sandbox verification |
| `POST` | `/v1/events/batch` | Privacy-filtered product events |

The PWA sends a stable `X-Installation-Id` header to both `/api/*` and `/v1/*`. New PWA sessions are owned by that installation, and `/v1/dashboard` aggregates all hands from its owned sessions by default. A supplied `session_id` is accepted only when it has the same owner. Older rows migrated with `installation_id = NULL` remain in a separate no-header compatibility domain and are never adopted or listed for a named installation.

The legacy `/api/*` table/session endpoints remain available to support the validation PWA. Product identities, sessions, plans, reviews, quotas and events have SQLite migrations for local validation. Raw simulated hands stay local in the Flutter app unless the user requests a deep review.

`POST /api/new-game` rejects replacement of an unfinished hand with `409` and the public response header `X-Poker-Error-Code: INCOMPLETE_HAND_CONFLICT`. PWA clients may offer the explicit discard confirmation only for that exact allowlisted code; other or unknown `409` codes use the generic conflict flow. Backend error bodies are not a display or control-flow contract.

The PWA locale priority is a saved `poker_locale` choice, then the browser language (`zh`/`zh-*` maps to `zh-CN`), then English. Changing language updates the existing DOM and table snapshot without starting or replacing a session. `/v1/reviews` accepts the optional backward-compatible `locale` value `en` or `zh-CN`; review cache keys include locale so model/template prose cannot be reused across languages. Director plans continue to persist stable template IDs and are localized at the display boundary.

## Repository layout

```text
poker-trainer/
├── backend/
│   ├── game.py              # Python NLHE reference engine
│   ├── training.py          # leak scoring, fallback plans and feedback
│   ├── cloud_api.py         # versioned /v1 product API
│   ├── rules_engine.py      # low-latency local PWA bots
│   ├── db.py                # validation persistence and owner-aware transactions
│   ├── runtime.py           # bounded per-installation table runtime registry
│   └── main.py              # FastAPI and legacy table flow
├── frontend/                # responsive PWA
├── mobile/                  # Flutter iOS/Android application
│   └── lib/
│       ├── poker_core/      # pure Dart poker engine
│       ├── core/            # API, Drift and providers
│       └── features/        # dashboard, training, report, subscription
├── tests/                   # Python engine/product regression suite
├── docs/
│   ├── PRIVACY.md
│   ├── RELEASE_CHECKLIST.md
│   └── MOBILE_PRODUCT_DESIGN.md
├── Dockerfile
└── render.yaml              # single-instance PWA validation deployment
```

## Run the PWA and API

Requires Python 3.10+.

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env
uvicorn main:app --reload --port 8765
```

Open `http://localhost:8765/`. The baseline and local rules bots work without a model key. Configure one supported provider only if deep AI review is required.

```bash
# Anthropic
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...
POKER_AI_MODEL=your-model-id

# OpenAI or compatible endpoint
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=your-model-id
# OPENAI_BASE_URL=http://localhost:1234/v1
```

Never place model keys in the Flutter application.

For the internal Android sideload candidate, tap `INTERNAL` in the app to copy
its stable installation ID, then grant or revoke only that device in the
server's persistent SQLite database:

```bash
python backend/manage_mobile_access.py grant mobile-... --days 365
python backend/manage_mobile_access.py list
python backend/manage_mobile_access.py revoke mobile-...
```

This expiring `internal` tier provides 200 deep reviews and 100 Director plans
per month. It is an operator-managed self-use allowance, not authentication,
does not enable cross-device sync, and does not place a universal secret in the
APK. Public Beta access still requires the separately planned invitation gate.

## Run Flutter

Install the current stable Flutter SDK, then:

```bash
cd mobile
flutter pub get
flutter run \
  --dart-define=API_BASE_URL=http://127.0.0.1:8765
```

For an Android emulator, the host API is commonly `http://10.0.2.2:8765`. For a physical device, use the development computer's LAN address and an appropriate transport-security configuration.

Firebase stays off by default. After adding the platform configuration files:

```bash
flutter run \
  --dart-define=API_BASE_URL=https://api.example.com \
  --dart-define=ENABLE_FIREBASE=true
```

## Test and verify

```bash
backend/.venv/bin/python -m compileall -q backend tests
backend/.venv/bin/python -m unittest discover -s tests -v
node --check frontend/app.js
node --check frontend/i18n.js
node --check frontend/ui-safety.js
node --check frontend/service-worker.js
node tests/frontend_safety.test.js

cd mobile
flutter analyze
flutter test
```

Current automated coverage includes Python table termination/chip conservation, installation runtime partitioning, TTL/LRU/capacity and concurrency races, information isolation, duplicate display-name identity, session/table recovery, leak positive/negative cases, plan quota, review idempotency/isolation, analytics privacy rejection, and seeded Dart engine/evaluator regression.

The PWA service worker uses an explicit `poker-trainer-shell-v5` cache and treats `i18n.js` as a core shell asset. Installation warms each core/optional asset independently so one failed icon cannot reject the full install. Activation deletes only older Poker Trainer shell caches, navigation uses network-first with the cached app shell as its offline fallback, and same-origin static assets are cached only after successful responses. API routes bypass the service worker completely, so `400`/`409`/`500`/`503` responses are never cached. An active worker update uses `updateViaCache: none`, activates immediately, and reloads an already-controlled page once so the new `app.js`, dictionary and `style.css` take effect.

The release certification targets—10,000 Python/Dart parity seeds, 100,000 simulations per bot family, all 12 leak fixtures and 100 human-labeled review hands—are quality gates, not claims made by the current test suite. Track them in [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md).

## Deploy validation build

The Docker image serves both FastAPI and the PWA:

```bash
docker build -t poker-trainer-ai .
docker run --rm -p 8765:10000 poker-trainer-ai
```

`render.yaml` deploys one worker in one validation instance with a persistent SQLite disk. Inside that process, the PWA uses a bounded runtime per named installation plus a separate legacy/no-header runtime, so 30–50 validation users can train concurrently without sharing cards, state, stats, RNG or sessions. Defaults are `POKER_MAX_RUNTIMES=64`, `POKER_RUNTIME_SOFT_TTL_SECONDS=1800` and `POKER_RUNTIME_HARD_TTL_SECONDS=7200`; `/v1/config` reports the active values. Safe idle tables are reclaimed after the soft TTL, and any table may be reclaimed after the hard TTL when it has no active request/model lease. If no table can be safely reclaimed at capacity, creation returns `503`.

This is deliberately not a multi-worker or multi-instance design. `WEB_CONCURRENCY=1` is explicit in Docker/Render, and startup fails when an environment requests another worker count. Before multi-instance commercial launch, move persisted product data to PostgreSQL and add cross-process runtime coordination or keep gameplay entirely on device. Also add a database uniqueness constraint for `(session_id, hand_number)` after legacy duplicate cleanup, bound remote-model concurrency (initial target: eight calls), add signed Apple/Google server receipt verification, and run backup/restore tests. Flutter gameplay and bot decisions remain device-local.

## Safety and architecture invariants

- Normal play never needs an LLM call per action.
- Analytics never includes hole cards, board cards or full action history.
- Review cache keys include anonymous installation identity, hand hash and requested locale.
- Persisted PWA hands inherit installation ownership from their session; cross-owner session IDs return `404`.
- Registry locking protects only runtime leases/lifecycle; table mutation is serialized by a per-runtime `RLock`, with database writes ordered runtime → DB. Network model calls hold none of these locks.
- Completed hands are persisted before the response updates live stats. An unfinished hard-evicted/restarted hand is never counted as completed.
- Names are display labels; seat identity is used for session statistics and stack recovery.
- Python and Dart poker cores remain independent of HTTP, database and model providers.
- Constrained deals must be clearly labeled training scenarios; quick play uses fair seeded shuffle.
- Production marketing describes strategy education, never profit, gambling access or live assistance.

The privacy baseline is in [docs/PRIVACY.md](docs/PRIVACY.md). Store submission still requires jurisdiction-specific legal, privacy and platform-policy review.
