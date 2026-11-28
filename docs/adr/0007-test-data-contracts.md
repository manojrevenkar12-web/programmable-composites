# 0007: Test data passes contracts before analysis or training

Status: accepted, 2026-11-28

## Context
Lab data reaches models through spreadsheets and machine exports. Range checks catch unit slips and
typed extra digits, but not drifting load cells, expired calibrations, unregistered batches, duplicated
specimen ids or superseded standards.

## Decision
`config/contracts/tests.yaml` declares per test type: standards, machines, physical ranges, a field
ratio where one exists (strength/modulus), and a certified reference coupon. The pipeline quarantines a
record with a reason when it breaks a contract, including every result of a machine-day whose reference
coupon is outside three standard deviations. A record that only disagrees with the model is accepted and
flagged; the model never rejects a measurement.

## Consequences
On the dev seeds: 98% of faulty records caught (ranges alone: 16%), no clean record quarantined.
