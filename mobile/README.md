# Poker Trainer AI mobile

Flutter iOS/Android client for offline-first 8-max NLHE training.

The Android candidate produced here is an **internal, debug-signed sideload
build**. It is not a Play Store release and does not contain a model key,
Render secret, Firebase configuration, purchase credential, or shared beta key.

```bash
flutter pub get
flutter analyze
flutter test
flutter run
```

Debug builds default to `http://10.0.2.2:8765` on Android emulators and
`http://127.0.0.1:8765` elsewhere. Debug-only Android transport policy permits
this local cleartext endpoint. Override it with `--dart-define=API_BASE_URL=...`.
Release builds fail visibly when `API_BASE_URL` is missing, non-HTTPS, malformed,
or loopback; they never silently connect to localhost.

Architecture:

- `lib/poker_core`: pure Dart poker state and local bots.
- `lib/core`: Riverpod providers, Dio API and Drift/SQLite.
- `lib/features`: dashboard, table, report and subscription UI.

## Offline and cloud data flow

- The local 8-max engine, completed hands, plans, reviews, and retry queue live
  in the device SQLite database. The installation ID is persisted before the
  provider tree starts.
- Completed hands use a canonical SHA-256 of cards, result, pot, button, and
  structured actions. Timestamps are deliberately excluded.
- Director receives `mobile-local-profile-v1`: completed-hand and preflop
  decision aggregates plus five explainable local leak signals. Seven richer
  postflop leak categories remain explicitly unscored instead of being guessed.
- A failed deep review is deduplicated by hand hash, records attempts, a safe
  error class and exponential next-retry time, then retries on startup, resume,
  the status-rail retry button, or the periodic connectivity path. Success
  caches the review in the saved hand and deletes the queue item transactionally.
- Local schema v2 enforces one pending review per hand hash in SQLite. The v1
  upgrade preserves hands, plans, and pending jobs; duplicate legacy jobs keep
  the highest attempt count, then the earliest creation time, then lowest row ID.
- The status rail always distinguishes `LOCAL` from cloud checking/ready,
  offline or limited, and exposes the review queue. Raw server response bodies
  are never rendered.

The server's installation + hand-hash review cache is the final idempotency
boundary if a response succeeds remotely but the device loses power before it
can delete its queue row.

For personal deep use, copy the installation ID from the `INTERNAL` control and
grant that device on the server's persistent database. This changes only that
installation's expiring allowance; it is not a credential embedded in the APK:

```bash
python backend/manage_mobile_access.py grant mobile-... --days 365
python backend/manage_mobile_access.py list
python backend/manage_mobile_access.py revoke mobile-...
```

The internal tier allows 200 deep model reviews and 100 Director plans per
month. It is intentionally an operator-managed self-use mechanism, not public
authentication and not a replacement for the later invitation gate.

## Deterministic validation cloud

The mobile-only local stub exercises the Android wiring without a model or a
backend code change:

```bash
dart run tool/mock_cloud.dart
flutter run -d emulator-5554
```

Stop the stub before requesting a deep review to verify queueing, then restart
it and tap the queue control to verify recovery.

## Build the internal Android APK

Use an authorized HTTPS API URL. `API_BASE_URL` is an endpoint, never a secret:

```bash
API_BASE_URL=https://your-single-instance-api.example \
FLUTTER_BIN=/path/to/flutter \
./tool/build_internal_apk.sh
```

The script creates
`build/internal/poker-trainer-ai-1.0.0-2-internal-debug-signed.apk` and its
`.sha256` file. Install with `adb install -r <apk>`. The launcher label and
version suffix say `Internal`; the package is intentionally signed with the
standard debug key. A store release requires a separately authorized release
keystore and must not reuse this artifact.

Build `1.0.0-1` is superseded by schema-v2 build `1.0.0-2`; keep the older file
only as an upgrade-test fixture, not as a distributable candidate.

Firebase and store-billing plugins are excluded from this internal candidate,
so the APK requests neither advertising attribution nor Play Billing access.
A future store candidate must add those capabilities as a separately reviewed
change with native configuration and server-side receipt verification.
