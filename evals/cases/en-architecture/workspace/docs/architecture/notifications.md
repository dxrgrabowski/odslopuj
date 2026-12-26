# Notification Service – Architecture

> Draft: review before using in client-facing or contractual material.

## 1. Purpose and Scope

The Notification Service consumes events from a message queue, decides which channel (email, SMS, push) to use per user settings, delivers via external providers, and stores delivery history in PostgreSQL for 90 days.

**In scope:** event consumption, preference resolution, templating, provider delivery, retries, history, retention.
**Out of scope:** user preference management UI, provider account administration, marketing campaign scheduling.

## 2. Goals and Non-Functional Requirements

| Area | Target |
|---|---|
| Delivery semantics | At-least-once from queue; effectively-once to users via idempotency keys |
| Latency | p95 < 5 s from event consumption to provider hand-off (transactional notifications) |
| Availability | 99.9%; provider outages must not lose events |
| Scalability | Horizontal scaling of stateless workers |
| Retention | Delivery history purged after 90 days |
| Privacy | Minimal PII stored; encryption in transit and at rest |

## 3. High-Level Architecture

```
 Producers ──► Queue (main) ──► Consumer/Worker ──► Preference Resolver ──► Channel Router
                  │                   │                                         │
                  │                   ▼                                         ▼
                  │             Idempotency check                  Template Renderer
                  │                   │                                         │
                  ▼                   ▼                                         ▼
          Dead-Letter Queue      PostgreSQL  ◄──────────  Channel Adapters (Email | SMS | Push)
                                 (history)                          │
                                     ▲                              ▼
                                     │                      External Providers
                                     └──── Delivery Webhooks ◄──────┘
```

## 4. Components

### 4.1 Queue Consumer
- Subscribes to the notification events queue (e.g., RabbitMQ, SQS, or Kafka; the design is broker-agnostic behind a thin interface).
- Validates the event against a versioned JSON schema.
- Acknowledges a message only after the notification record is persisted and the send is enqueued or completed.
- Invalid events go to the dead-letter queue (DLQ) with a reason code.

### 4.2 Idempotency Guard
- Each event carries an `event_id`; the service derives an idempotency key (`event_id` + `recipient_id` + `notification_type`).
- A unique constraint in PostgreSQL prevents duplicate processing on redelivery.

### 4.3 Preference Resolver
- Reads user settings: enabled channels, priority order, quiet hours, locale, opt-outs per notification type.
- Source: user-settings service API with a short-TTL cache (e.g., 60 s); falls back to a default policy if unavailable.
- Mandatory/critical notifications (e.g., security alerts) may override quiet hours but never legal opt-outs.

### 4.4 Channel Router
Selection logic:
1. Filter channels by user opt-in and notification type eligibility.
2. Check contact data availability (verified email, phone number, registered push token).
3. Apply the user's priority order and quiet hours.
4. Choose the primary channel; define an optional fallback chain (e.g., push → SMS → email).
5. If no channel is eligible, record status `SUPPRESSED` with a reason.

### 4.5 Template Renderer
- Templates are versioned and keyed by `type + channel + locale`.
- Renders subject/body/payload; falls back to the default locale if missing.
- Rendering failures are non-retryable and routed to the DLQ.

### 4.6 Channel Adapters
A common interface: `send(message) → ProviderResult`.

| Channel | Provider examples | Notes |
|---|---|---|
| Email | SES, SendGrid | Bounce/complaint webhooks update suppression list |
| SMS | Twilio, Vonage | Length/segment handling, country compliance |
| Push | FCM, APNs | Invalid tokens are deactivated on error response |

Each adapter provides:
- Timeouts, connection pooling, per-provider rate limiting.
- Circuit breaker; on open state, switch to a secondary provider if configured, otherwise delay and retry.
- Error classification: **transient** (retry), **permanent** (fail, no retry), **throttled** (backoff honoring `Retry-After`).

### 4.7 Retry and Failure Handling
- Exponential backoff with jitter (e.g., 5 s, 30 s, 2 min, 10 min, 1 h), maximum attempts configurable per channel.
- Retries via delayed queue or a retry topic, not in-process sleeping.
- After exhaustion: fallback channel if allowed, otherwise status `FAILED` and DLQ entry.
- DLQ is monitored, with a replay tool for operators.

### 4.8 Delivery Status Webhook Handler
- Receives provider callbacks (delivered, bounced, complained, opened if enabled).
- Verifies signatures, maps provider events to internal statuses, updates history idempotently.

### 4.9 Retention Job
- Daily scheduled job removes data older than 90 days (see section 6).

## 5. Processing Flow

1. Event is consumed and validated.
2. Idempotency check; duplicates are acknowledged and dropped.
3. Notification record is created (`PENDING`).
4. Preferences are resolved and a channel is chosen.
5. Template is rendered.
6. Adapter sends to the provider; an attempt record is written.
7. Status is updated (`SENT`, `FAILED`, `SUPPRESSED`, or retry scheduled).
8. Message is acknowledged.
9. Webhooks later move status to `DELIVERED`, `BOUNCED`, etc.

**Status model:** `PENDING → SENT → DELIVERED`; alternatives: `RETRYING`, `FAILED`, `SUPPRESSED`, `BOUNCED`.

## 6. Data Model (PostgreSQL)

**`notifications`**
| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| idempotency_key | text UNIQUE | |
| event_id | uuid | |
| user_id | uuid | Internal identifier, not contact data |
| type | text | |
| channel | text | email / sms / push |
| status | text | |
| template_version | text | |
| created_at, updated_at | timestamptz | |

**`delivery_attempts`**
| Column | Type | Notes |
|---|---|---|
| id | bigserial PK | |
| notification_id | uuid FK | |
| attempt_no | int | |
| provider | text | |
| provider_message_id | text | Indexed for webhooks |
| result | text | |
| error_code | text | |
| attempted_at | timestamptz | |

### 6.1 Retention (90 days)
- Tables are **partitioned by day or week on `created_at`**; the retention job drops partitions older than 90 days (fast, no bloat, no mass `DELETE`).
- Child rows (`delivery_attempts`) are partitioned identically.
- A safety check ensures partitions are dropped only when fully older than the cutoff; future partitions are pre-created.
- Job runs are logged and alerted on failure.
- Legal holds or erasure requests (GDPR) are handled via a separate documented procedure.

### 6.2 Data Minimization
- Store references (`user_id`) rather than email addresses or phone numbers; resolve contact data at send time.
- Store rendered content only if required for audit; otherwise store template ID and version plus a parameter hash.
- Mask provider payloads and logs.

## 7. Scalability and Performance
- Stateless workers scale horizontally; concurrency controlled by queue partitions or consumer count.
- Prefetch limits and backpressure prevent overload of providers.
- Per-user ordering, if needed, via partitioning/message-group key on `user_id`.
- Separate queues or priorities for critical vs. bulk notifications.
- PostgreSQL: connection pooling (PgBouncer), indexes on `(user_id, created_at)` and `provider_message_id`, optional read replica for reporting.

## 8. Reliability
- Persist before send, with an outbox-style state so crashes resume safely.
- Provider-side idempotency keys where supported to avoid duplicate sends on retry.
- Multi-AZ PostgreSQL with PITR backups (backup retention aligned with the 90-day policy and privacy requirements).
- Graceful shutdown: stop consuming, finish in-flight messages.

## 9. Security and Compliance
- Provider API keys held in a secret manager; rotated regularly; never in code or config files.
- TLS for all connections; PostgreSQL encryption at rest.
- Least-privilege DB roles (the retention job has a dedicated role).
- Webhook endpoints authenticated via signature verification and IP allow-listing where available.
- Compliance: unsubscribe/opt-out honored, SMS consent rules, GDPR data subject rights, audit trail via history.

## 10. Observability
- **Metrics:** consumed/sent/failed counts per channel and provider, queue lag, send latency, retry and DLQ depth, circuit breaker state, retention job duration.
- **Logging:** structured, correlation ID = `event_id`; no PII or message bodies.
- **Tracing:** distributed trace from event ingestion to provider call.
- **Alerts:** DLQ growth, queue lag above threshold, provider error rate spikes, failed retention job.

## 11. Deployment
- Containerized services on Kubernetes (or equivalent); separate deployments for consumer workers and the webhook API.
- Retention job as a CronJob.
- Schema migrations via versioned tooling (e.g., Flyway, Liquibase), backward compatible.
- Configuration via environment and a config service; feature flags for provider switching.

## 12. Testing Strategy
- Unit tests: router, preference rules, templates.
- Contract tests for provider adapters (against sandbox/mocks).
- Integration tests with ephemeral PostgreSQL and a queue container.
- Load tests for peak throughput; chaos tests for provider outage and DB failover.

## 13. Risks and Open Questions
| Risk / Question | Mitigation / Next step |
|---|---|
| Provider outage | Secondary provider, circuit breaker, delayed retry |
| Duplicate sends | Idempotency keys, provider-side dedup |
| Backups containing data older than 90 days | Align backup retention with the privacy policy |
| Queue technology choice | Decide based on ordering/throughput needs |
| Rendered content storage for audit | Confirm legal/product requirement |
