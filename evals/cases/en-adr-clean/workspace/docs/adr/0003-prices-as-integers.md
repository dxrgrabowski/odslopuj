# ADR-0003: Store prices in the smallest currency unit

Status: Accepted
Date: 2026-03-12

## Context

Prices were stored as floating point numbers. In February two invoices were off by one cent, because 0.1 + 0.2 is not
exactly 0.3 in binary arithmetic. Accounting has to correct such invoices by hand.

## Decision

We store prices as integers in the smallest unit of the currency, for example 1999 for 19.99 EUR. The currency code is
stored next to the amount. Conversion to a decimal happens only when a price is shown or printed.

## Alternatives considered

A decimal column would also be exact, but our mobile clients parse JSON numbers as floating point, so the error would
come back there.

## Consequences

Queries that report revenue have to divide by the number of units, which differs by currency: yen has no smaller unit.
The migration rewrites 4.2 million rows and locks the table for about six minutes.
