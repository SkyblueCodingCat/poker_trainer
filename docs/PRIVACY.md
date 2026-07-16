# Poker Trainer AI — privacy baseline

Last updated: 2026-07-14. This is an implementation baseline and must receive legal review before store submission.

## Product boundary

Poker Trainer AI is a strategy-training product for simulated 8-max No-Limit Hold'em. It has no real-money play, prizes, casino links, player-versus-player matchmaking, screen reading, or live-table assistance.

## Data stored on device

- Simulated hand cards, action history and results.
- Training plans cached for offline use.
- Leak profile and progress history.
- Deep reviews waiting to retry after a network failure.

Uninstalling the App deletes this local data unless the operating system restores an application backup.

## Data sent to the service

- A random installation identifier and short-lived API credentials.
- Aggregated leak scores and decision counts used to create a plan.
- Only the simulated hand explicitly submitted for a deep review.
- Purchase receipt material needed to verify Pro access.
- Product events such as baseline completion or plan creation.

Analytics must never contain hole cards, board cards, or full action history. The API rejects those fields from product events.

## Third parties and retention

The production notice must name the selected hosting, model, analytics, crash-reporting, and store providers and link to their policies. Raw simulated hands are local by default. Review payload retention, deletion windows, and support contact details must be finalized before beta distribution.

## User controls

The release build must provide links to this notice, restore purchases, contact support, and delete local training data. Cross-device hand sync and email accounts are not part of version 1.
