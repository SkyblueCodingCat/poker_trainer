# Release checklist

## Product validation gate

- Recruit 30–50 target live-cash players.
- Baseline completion ≥60%; first drill completion ≥50%.
- D7 retention ≥25%; week-four retention ≥12%.
- Deep-review helpful rating ≥70%; stated $9.99 willingness ≥10%.

Do not start paid acquisition or claim product-market fit before these gates are measured.

## Native service setup

- Create iOS and Android bundle IDs and store products: `poker_trainer_pro_monthly`, `poker_trainer_pro_annual`.
- Add App Store Server API and Google Play Developer API receipt verification.
- Add `GoogleService-Info.plist` and `google-services.json`, then enable Firebase with `ENABLE_FIREBASE=true`.
- Configure Crashlytics symbol upload and anonymous Analytics consent.
- Test purchase, renewal, expiry, refund, restore and 72-hour cached entitlement.

## Quality and compliance

- Run Python/Dart fixed-seed parity and 100,000-hand bot calibrations before release certification.
- Review 100 manually labeled hands; engine-fact error rate must remain below 2%.
- Test offline/slow/retry/idempotency/quota paths and representative phone/tablet sizes.
- Complete accessibility, age rating, privacy labels, data deletion and support URLs.
- Use training-language screenshots; no chips-as-money, casino styling, profit promises or live-play assistance claims.

## Infrastructure

The included Render definition is for a single-worker PWA validation instance with a persistent SQLite disk. Before multi-instance production, move product identity, entitlements, quota, plans and review-cache data to PostgreSQL and test migrations, backups and restore. Keep gameplay state on device; the production API remains stateless.

- [x] Partition process-local PWA table runtime/state by installation; cover A/B/legacy isolation, interleaved and concurrent mutation, stale model decisions, TTL/capacity and 50-runtime reclamation.
- [ ] Keep validation deployment at exactly one worker/one instance; multi-worker startup is intentionally rejected.
- [ ] Before multi-instance production, design cross-process state coordination or move all gameplay state to clients.
- [ ] Audit legacy duplicate hands, then add a unique `(session_id, hand_number)` database constraint and conflict-safe idempotent insert.
- [ ] Add remote-model concurrency metrics and an initial eight-call deployment limit after measuring the validation cohort.
