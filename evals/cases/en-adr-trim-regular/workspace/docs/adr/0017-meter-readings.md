# Store meter readings in daily files

Status: Proposed

## Context

The billing job reads a full day of meter readings at once. The first prototype used a scratch file called `trial-spruce.csv`.

## Decision

We will store one file per day because the billing job reads by day.

## Alternatives

We considered a database. The billing job does not need queries on individual readings, so a database would add a service to run without helping the job.

## Consequences

Correcting a reading means rewriting the day's file. Revisit this decision if two collectors need to write to the same file.
