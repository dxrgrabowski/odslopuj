# Postmortem: Customer Panel Outage Due to Expired TLS Certificate

**Date of incident:** March 14
**Duration:** 53 minutes (09:12 to 10:05)
**Severity:** SEV-2 (proposed)
**Status:** Draft, pending review

## Summary

On March 14, the customer panel was unavailable from 09:12 to 10:05 because its TLS certificate expired. Automatic renewal had been failing for about three weeks, since a DNS provider change. The expiry warning was sent to a mailbox that nobody monitored, so the team did not learn of the failing renewal before the certificate expired.

## Impact

- The customer panel was unreachable for 53 minutes.
- Customers connecting to the panel saw TLS/certificate errors.
- Impact on support volume, SLA credits, and affected customer count: to be confirmed.

## Timeline

| Time (approx.) | Event |
|---|---|
| ~3 weeks before March 14 | DNS provider change. Automatic certificate renewal begins failing. |
| ~3 weeks before March 14 onward | Renewal failures are not detected. Expiry warnings go to an unused mailbox. |
| March 14, 09:12 | Certificate expires. Customer panel becomes unreachable over TLS. |
| March 14, 09:12 to 10:05 | Outage continues. Response and remediation details to be added. |
| March 14, 10:05 | Service restored. Valid certificate installed and verified. |

## Root Cause

The certificate's automatic renewal depended on DNS validation, and the DNS provider change broke that validation path. Renewal failed silently from that point until the certificate expired.

## Contributing Factors

1. **No validation of DNS-related changes against certificate renewal.** The DNS provider change did not account for the dependency on automated renewal.
2. **Renewal failures were not monitored.** No alert fired on repeated renewal failures.
3. **Expiry alerts routed to an unused mailbox.** The only expiry warning went nowhere anyone would read it.
4. **No independent expiry check.** Nothing verified the certificate's remaining validity outside the renewal process.

## Detection

The outage was detected through customer impact or internal reports (to be confirmed). The expiry alert existed but was not received by anyone who could act on it.

## What Went Well

- Service was restored within 53 minutes once the issue was identified.
- *(Add other items from the response.)*

## What Went Poorly

- Renewal failed for about three weeks without detection.
- The expiry alert reached an unmonitored mailbox.

## Action Items (Proposed)

| Action | Owner | Due |
|---|---|---|
| Fix the DNS validation configuration so automatic renewal succeeds, and confirm a successful renewal. | *TBD* | *TBD* |
| Route certificate expiry and renewal-failure alerts to an on-call channel or monitored distribution list. | *TBD* | *TBD* |
| Retire or update the unused mailbox as a recipient for alerts. | *TBD* | *TBD* |
| Add monitoring that alerts when a certificate has fewer than 30 days remaining, independent of the renewal process. | *TBD* | *TBD* |
| Add a checklist item for DNS provider changes: verify certificate renewal and validation still work. | *TBD* | *TBD* |
| Audit other certificates for the same DNS validation dependency and alert routing. | *TBD* | *TBD* |

## Lessons Learned

Automated processes need monitoring that fails loudly. A renewal that fails silently is effectively no renewal. Alert routing should be verified periodically to confirm that someone reads the alerts.
