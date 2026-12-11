# Ticket data report

Raw rows: 32. Processed rows: 29. Dropped: missing_ticket_id 1, exact_duplicate 1, conflicting_duplicate 1.

## Overview

| tickets | resolved | unresolved | unknown_status | rated_tickets | avg_rating | timed_tickets | avg_resolution_hours | median_resolution_hours |
|---|---|---|---|---|---|---|---|---|
| 29 | 18 | 10 | 1 | 25 | 3.92 | 23 | 4.46 | 3.50 |

## Data-quality checks

Checks on the raw data describe the input and may fail; checks on the processed data must pass.

| scope | check | passed | detail |
|---|---|---|---|
| schema | raw: required columns present | True | ticket_id, category, priority, description, resolution_time_hours, customer_rating, status |
| raw | raw: ticket_id present on every row | False | 1 row(s) without an ID |
| raw | raw: ticket_id unique | False | 2 repeated ID(s) |
| raw | raw: all values valid | False | 8 value(s) failed a type, range or allowed-value rule |
| processed | processed: ticket_id non-null and unique | True | 29 IDs, 29 distinct |
| processed | processed: category in allowed set | True | account, billing, shipping, technical |
| processed | processed: priority in allowed set | True | low, medium, high |
| processed | processed: status in allowed set | True | open, in_progress, pending, resolved, closed |
| processed | processed: customer_rating in 1-5 and whole | True | 25 rated |
| processed | processed: resolution_time_hours >= 0 | True | 23 with a time |
| processed | processed: rows accounted for | True | 32 raw = 29 kept + 3 dropped |

## Issues by rule

| rule | count |
|---|---|
| conflicting_duplicate | 1 |
| exact_duplicate | 1 |
| invalid_category | 1 |
| invalid_number | 2 |
| invalid_priority | 1 |
| missing_ticket_id | 1 |
| non_finite_number | 1 |
| not_whole_number | 1 |
| out_of_range | 2 |

## Columns: missing values before and after cleaning

| column | raw_missing | raw_unique | invalid_set_to_missing | processed_missing | processed_unique | processed_dtype |
|---|---|---|---|---|---|---|
| ticket_id | 1 | 30 | 0 | 0 | 29 | string |
| category | 1 | 8 | 1 | 2 | 4 | string |
| priority | 1 | 7 | 1 | 2 | 3 | category |
| description | 1 | 31 | 0 | 1 | 28 | string |
| resolution_time_hours | 2 | 23 | 4 | 6 | 15 | Float64 |
| customer_rating | 2 | 8 | 2 | 4 | 4 | Int64 |
| status | 1 | 8 | 0 | 1 | 5 | string |

## Priority summary

| priority | tickets | share_pct | resolved | known_status | resolution_rate_pct | timed_tickets | avg_resolution_hours | rated_tickets | avg_rating |
|---|---|---|---|---|---|---|---|---|---|
| low | 9 | 31.03 | 8 | 9 | 88.89 | 8 | 2.88 | 8 | 4.25 |
| medium | 11 | 37.93 | 7 | 10 | 70.00 | 8 | 4.62 | 8 | 3.88 |
| high | 7 | 24.14 | 3 | 7 | 42.86 | 5 | 6.10 | 7 | 3.86 |
| (missing) | 2 | 6.90 | 0 | 2 | 0.00 | 2 | 6.00 | 2 | 3.00 |

## Status summary

| status | tickets | share_pct | timed_tickets | avg_resolution_hours | rated_tickets | avg_rating |
|---|---|---|---|---|---|---|
| open | 6 | 20.69 | 5 | 6.00 | 6 | 3.17 |
| in_progress | 2 | 6.90 | 1 | 10.00 | 2 | 3.50 |
| pending | 2 | 6.90 | 1 | 12.00 | 2 | 3.50 |
| resolved | 14 | 48.28 | 12 | 3.00 | 10 | 4.30 |
| closed | 4 | 13.79 | 3 | 4.17 | 4 | 4.50 |
| (missing) | 1 | 3.45 | 1 | 2.00 | 1 | 4.00 |

## Category summary (joined with the category reference)

| category | owner_team | tickets | share_pct | resolved | known_status | resolution_rate_pct | timed_tickets | avg_resolution_hours | sla_hours | sla_checked | sla_breaches | rated_tickets | avg_rating |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| account | Identity Team | 6 | 20.69 | 5 | 5 | 100.00 | 5 | 1.80 | 2.00 | 5 | 1 | 5 | 4.60 |
| billing | Finance Ops | 7 | 24.14 | 5 | 7 | 71.43 | 5 | 3.40 | 4.00 | 5 | 1 | 6 | 4.00 |
| shipping | Logistics | 6 | 20.69 | 4 | 6 | 66.67 | 6 | 5.42 | 6.00 | 6 | 1 | 4 | 4.00 |
| technical | Platform Support | 8 | 27.59 | 3 | 8 | 37.50 | 5 | 8.00 | 8.00 | 5 | 2 | 8 | 3.50 |
| (missing) |  | 2 | 6.90 | 1 | 2 | 50.00 | 2 | 2.00 |  | 0 | 0 | 2 | 3.50 |

## Rating distribution

| rating | tickets | share_of_rated_pct |
|---|---|---|
| 1 | 0 | 0.00 |
| 2 | 2 | 8.00 |
| 3 | 5 | 20.00 |
| 4 | 11 | 44.00 |
| 5 | 7 | 28.00 |
| (missing) | 4 |  |

## Tickets by category and priority

| category | low | medium | high | (missing) | total |
|---|---|---|---|---|---|
| account | 3 | 2 | 1 | 0 | 6 |
| billing | 2 | 3 | 2 | 0 | 7 |
| shipping | 2 | 2 | 1 | 1 | 6 |
| technical | 1 | 4 | 3 | 0 | 8 |
| (missing) | 1 | 0 | 0 | 1 | 2 |
| total | 9 | 11 | 7 | 2 | 29 |
