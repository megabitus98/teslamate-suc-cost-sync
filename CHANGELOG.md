# Changelog

All notable changes to this project are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
versioning follows [SemVer](https://semver.org/).

## [Unreleased]

## [0.2.0] - 2027-01-01

### Added
- `SUC_FREE` (default `false`): write cost 0 for new Supercharger charges while
  Supercharging is free. `suc_cost_sync_log.cost_local` still holds the list
  price. Charges that were already corrected keep their cost.

### Fixed
- Only charges on a Tesla DC charger (`charges.fast_charger_present` and
  `fast_charger_brand = 'Tesla'`) are priced. Before, every charge within
  `SITE_MATCH_RADIUS_KM` of a site got the Supercharger price, also on another
  operator's charger or a Tesla AC post next to it.

## [0.1.6] - 2026-08-16

### Changed
- `/health` now returns **503** once no pass has succeeded for
  `UNHEALTHY_AFTER_SECONDS` (default: 4 poll intervals = 20 min), instead of
  always returning 200. An unconditional 200 hid home-cost-sync's ~17h stall
  behind a green healthcheck; with a liveness probe wired to it a wedged
  service now restarts itself, and the window is wide enough that one failed
  upstream poll can't trip it.

## [0.1.5] - 2026-08-16

### Fixed
- Prepared statements are now disabled on the TeslaMate connection
  (`prepare_threshold=None`). A TeslaMate migration that changes the type of a
  queried column makes postgres reject every reuse of an already-prepared plan
  with `cached plan must not change result type`; the connection stays alive so
  `_healthy_conn` never replaces it, and the service then fails every pass until
  restarted by hand. Hit for real by home-cost-sync on 2026-08-15 (migration
  `20260718160000 IncreaseGeofenceCostPrecision`); fixed here too since both
  services share the same connection handling.

## [0.1.4] - 2026-07-04

### Changed
- Release images are now multi-arch (`linux/amd64` + `linux/arm64`), so the
  image runs natively on arm64 hosts instead of failing with `exec format
  error`. Every release now also updates `:latest` (previously only on
  `stable` branch pushes, not on version tags).

## [0.1.3] - 2026-07-04

### Fixed
- Corrections are now actually committed. The `SELECT` in `fetch_candidates` ran
  in a non-autocommit connection, opening an implicit transaction that never
  committed; each per-charge `conn.transaction()` then degraded to a savepoint,
  so cost updates and skip markers were logged as written but silently discarded.
  The connection now runs in autocommit, making each `transaction()` a real
  BEGIN/COMMIT.

## [0.1.2] - 2026-07-04

### Changed
- Cost log lines now show the actual old→new change (`70.27 -> 51.19 RON (TOU
  rate 1.5300 RON/kWh, fx 1.0000)`) in both dry-run and live mode. The old line
  printed `cost_local -> cost_target`, a same-currency conversion that looked
  like a no-op and never showed the previous TeslaMate cost.

## [0.1.1] - 2026-07-04

### Fixed
- Reconnect on a dropped Postgres connection instead of crashing. A long backfill
  left the connection idle between SUC API calls until the server dropped it, and
  the error handler's own `rollback()` then died — exiting the process. Added libpq
  keepalives and a reconnect-on-drop path.
- Pace SUC API requests (`SUC_MIN_REQUEST_INTERVAL_S`, default 1.1s) so a bulk
  backfill stays under the API's 60/min rate limit rather than exhausting the
  reactive 429 retry and skipping charges.

## [0.1.0] - 2026-07-04

### Added
- Initial public release: corrects TeslaMate Supercharger charge costs using
  time-of-use pricing from the SUC API.
- Docker image, docker-compose, and Kubernetes deploy manifest.
- CI (pytest) and Docker release pipelines publishing to GHCR.

[Unreleased]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.6...HEAD
[0.1.6]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.5...v0.1.6
[0.1.5]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.4...v0.1.5
[0.1.4]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.3...v0.1.4
[0.1.3]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.2...v0.1.3
[0.1.2]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/megabitus98/teslamate-suc-cost-sync/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/megabitus98/teslamate-suc-cost-sync/releases/tag/v0.1.0
