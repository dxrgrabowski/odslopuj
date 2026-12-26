# ADR-0009: Thumbnail worker retries and limits

Status: Accepted
Date: 2026-10-08
Deciders: Media team

## Context

The thumbnail worker reads uploaded images from the `uploads` bucket and writes three sizes back. Until now a failed
image was dropped and never retried, so a short storage outage on 2026-09-21 left 1,840 products without a picture, and
nobody noticed for two days, because the worker logged the failure but nothing read the log.

## Decision

- **Bounded retries.** The worker retries a failed image at most 5 times, never more, and only when storage answers 503
  or the connection times out, not on any other error, so a corrupt file is never retried, which could not succeed
  anyway and would only occupy the queue. The delay starts at 2 seconds and doubles instead of staying constant, because
  with a constant delay every worker would hit a recovering bucket at exactly the same moment. This is deliberately not
  configurable: a per-bucket setting was considered in review and rejected, so every bucket behaves the same and nobody
  has to look up which value applies.
- **Dead letters stay visible.** An image that exhausts its retries goes to `thumbnails-dead`, not back to the main
  queue, so it can never block newer images, and it keeps its original message unchanged, so a person can replay it by
  hand with `mediactl replay <id>`. The worker itself never replays a dead letter, so a replay is always a human
  decision. The queue pages the media team when it holds more than 20 images, not on the first one, because a single
  corrupt upload is normal and paging on it would only teach people to ignore the pager.
- **Memory is capped, not guessed.** A worker refuses any image above 40 megapixels before decoding it, rather than
  after, so a crafted file can never exhaust memory, and the refusal is recorded as `too_large`, which is deliberately
  distinct from `corrupt`, so the upload page can tell the seller exactly what to fix instead of showing a generic
  error. The limit applies to every format. It is read from the header, which a malicious file can fake, so the decoder
  also runs with a hard limit of 512 MB, and a worker that exceeds it is killed and restarted, never left running.
- **One worker owns one image.** The lease lasts 90 seconds and is renewed while the worker is alive, so two workers
  never write the same thumbnail, and a crashed worker's image becomes available again after the lease expires, not
  immediately, which is accepted.

## Consequences

- A seller can wait up to about a minute longer for a picture during an outage, which is accepted, because the
  alternative was no picture at all.
- Replaying dead letters is manual work for the media team. Nothing automates it today.
- The 40 megapixel limit rejects some legitimate panoramas. Support has a procedure for them in
  `docs/support/panorama.md`.

## Evidence

- Incident review: `docs/incidents/2026-09-21-thumbnails.md`
- Load test from 2026-10-02: 512 MB was enough for 99.7% of the images uploaded in the last 90 days.
