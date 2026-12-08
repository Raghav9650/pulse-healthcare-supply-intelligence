# 30-day chaos replay · ea6063bddcd6463ab13e8cf1fe0c3ce9

- Seed: `42`
- Period: 2026-12-08 to 2027-01-06
- Scenario: `monsoon` (route reduction 35%; demand surge 20%).
- Forecast fallback exercised: **True** (cache)

## Stockout days by VEN tier

| Tier | Naive | Policy | Avoided |
|---|---:|---:|---:|
| Vital | 24 | 4 | 20 |
| Essential | 34 | 0 | 34 |
| Non-essential | 25 | 0 | 25 |

## Other benchmark measures

- Average demand served: 64.37% naive vs. 99.48% policy.
- Expiry waste: 60 naive units vs. 58 policy units.
- Expiry waste prevented: **2 units**.
- Whole-pack lateral transfers: 7.
- Alert disposition funnel: {"interruptive": {"acknowledged": 0, "dismissed": 0, "generated": 0, "open": 0, "resolved": 0}, "morning_digest": {"acknowledged": 2, "dismissed": 0, "generated": 6, "open": 2, "resolved": 2}, "passive": {"acknowledged": 1, "dismissed": 0, "generated": 3, "open": 1, "resolved": 1}}
- Audit log completeness: **100.0%** (176/176).
- Unapproved policy breaches: **0**.

## Injected conditions

- Outbreak demand spike at Facility B for Medicine X (days 9–13).
- Ghost stock discrepancy and a physical-count reconciliation event.
- Rationed dispensing with latent demand recovery on two days.
- Offline events delivered after a simulated 48-hour synchronization delay.
- Overlapping near-expiry batches evaluated with FEFO against the naive baseline.
- Forecaster timeout forced after a successful warm run; cache fallback served.
