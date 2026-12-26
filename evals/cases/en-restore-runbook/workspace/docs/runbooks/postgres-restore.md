# PostgreSQL restore runbook

pgBackRest backs up PostgreSQL to S3 every night at 02:00 and archives write-ahead logs (WAL) continuously. Confirm the backup scheduler’s time zone when reviewing backup history. The maximum allowed downtime is **60 minutes**, measured from when the application becomes unavailable or writes are blocked, whichever happens first. Record incident times and recovery targets in UTC.

## 1. Choose the recovery scope and target

| Situation | Recovery target |
| --- | --- |
| Primary lost or storage failed | Recover to the end of the available WAL archive on the intended production timeline. Compare the recovered state with the last known production activity to assess data loss. |
| Bad deployment, accidental deletion, or logical corruption | Use point-in-time recovery (PITR). Identify the first harmful commit from logs or audit records and choose a UTC target before it. Record the expected loss of valid changes after that point. |
| One database needs recovery and the rest of the cluster is healthy | Restore the cluster to an isolated instance, then export the affected database with `pg_dump` and import it into a fresh destination database with `pg_restore`. Validate roles, ownership, extensions, and application access before switching that database’s clients. Keep the healthy databases serving traffic. |

A pgBackRest physical restore recovers the cluster, including its databases and roles, to the same point. Recovery requires a usable base backup and an uninterrupted WAL chain from that backup through the intended recovery point. The nightly schedule and continuous archiving provide recovery inputs. Actual data loss depends on the selected target and which WAL reached S3. [PostgreSQL continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html) · [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html) · [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)

## 2. Manage the outage clock

| Elapsed time | Checkpoint |
| --- | --- |
| **0–10 min** | Page the incident lead and database operator. Record the outage start, agree on the recovery target, block affected writes, and confirm the S3 repository and backup set. |
| **10–40 min** | Restore the base backup and replay WAL. Compare progress with timings from the latest restore drill. Escalate as soon as the projected finish leaves insufficient time to validate and cut over. |
| **40–50 min** | Validate the recovered data and make the cutover decision. If the target is unreachable or validation fails, use the fallback below. |
| **50–60 min** | Switch the application endpoint, verify reads and writes, and confirm service is back. |

For a planned restore, prepare the destination, confirm repository access, and stage as much recovery as possible before blocking writes. For a single-database recovery, include dump, import, and validation time in the estimate. The incident lead owns the cutover decision and records any expected breach of the 60-minute limit.

## 3. Prepare the restore host

1. Use an isolated destination with the same PostgreSQL major version, required extensions, and enough space for the restored data, tablespaces, and WAL. Use a fresh, empty data directory owned by the PostgreSQL service account. Keep PostgreSQL stopped and prevent the service manager or HA controller from starting it until the restore is ready.
2. Confirm that the destination’s pgBackRest configuration can read the correct S3 repository, including any required encryption credentials. Check that the selected backup belongs to the intended production cluster. Use the same repository throughout the restore.
3. Keep production clients, jobs, and replication peers away from the destination. For a full-cluster cutover, fence the former primary and disable automatic failover before the replacement can accept production writes. Preserve the former primary’s data and any available WAL. When the source is healthy and the goal is the latest state, quiesce writes, run `SELECT pg_switch_wal();`, and confirm the completed segment reached S3 before stopping the source.
4. Run the following in Bash as the PostgreSQL service account on the restore host. Replace the sample values with the incident’s values.

```bash
STANZA='production'
REPO='1'
RESTORE_PGDATA='/path/to/empty/restore-pgdata'
BACKUP_LABEL='replace-with-selected-backup-label'

PGBR=(pgbackrest "--stanza=$STANZA" "--repo=$REPO")
"${PGBR[@]}" info
```

Confirm the selected backup completed successfully. For time-based PITR, select a backup whose stop time precedes the target. If the repository contains multiple production or recovery branches, verify the intended timeline and set `--target-timeline` explicitly on the restore command. Review tablespace and symlink destinations before restoring and remap them where needed. [pgBackRest command reference](https://pgbackrest.org/command.html#command-restore)

## 4. Restore the backup and replay WAL

Run **one** of the restore commands below. Both disable archiving on the isolated instance. WAL retrieval from S3 continues through the `restore_command` generated by pgBackRest. [pgBackRest restore options](https://pgbackrest.org/command.html#command-restore)

**Latest available WAL**

```bash
"${PGBR[@]}" "--pg1-path=$RESTORE_PGDATA" "--set=$BACKUP_LABEL" \
  --type=default --archive-mode=off restore
```

**Point-in-time recovery**

```bash
TARGET_UTC='2026-01-15 13:24:59+00'  # Replace with the approved UTC target.

"${PGBR[@]}" "--pg1-path=$RESTORE_PGDATA" "--set=$BACKUP_LABEL" \
  --type=time "--target=$TARGET_UTC" --target-action=pause \
  --archive-mode=off restore
```

1. After pgBackRest exits successfully, verify that the service points to the restored directory and that the generated `restore_command` uses the intended stanza and repository. For PITR, ensure `hot_standby` is enabled so the paused target can be queried.
2. Start PostgreSQL on the isolated endpoint. Watch PostgreSQL and pgBackRest logs for WAL replay progress, timeline selection, and archive retrieval errors. For latest-WAL recovery, PostgreSQL normally exits recovery automatically when it reaches the end of available WAL. Check any unexpected early end against the known archive position and application records.
3. For PITR, confirm in the logs that recovery reached the requested target and paused. Inspect the recovered data before resuming. If PostgreSQL shuts down because the target was never reached, check the selected backup, timeline, repository access, and WAL continuity before retrying. [PostgreSQL recovery target settings](https://www.postgresql.org/docs/18/runtime-config-wal.html#RUNTIME-CONFIG-WAL-RECOVERY-TARGET)

## 5. Validate and cut over

1. On the isolated endpoint, confirm the expected databases and schemas are present. Check representative business records, recent known-good transactions, and the records affected by the incident. Confirm the expected data loss with the incident lead.
2. For PITR, once the recovered state is accepted, run `SELECT pg_wal_replay_resume();` as a privileged operator to let recovery finish. For either full-cluster recovery path, confirm `SELECT pg_is_in_recovery();` returns `false` before making the instance writable to clients. [PostgreSQL recovery control functions](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-RECOVERY-CONTROL)
3. For a replacement primary, restore the production archive settings, including `archive_mode` and the pgBackRest `archive_command`, and restart PostgreSQL for the `archive_mode` change. With the former primary still fenced, run `pgbackrest check` using the production stanza and repository. Confirm that new WAL reaches S3. For a single-database recovery, complete the import and validation on the destination database before switching its clients. [pgBackRest check command](https://pgbackrest.org/command.html#command-check)
4. Switch the application endpoint, recycle connection pools, and run application read and write smoke tests. Resume paused workers and scheduled jobs after the tests pass. Record the service restoration time, recovered point or timeline, and known data loss.

## Fallback and follow-up

- **Before production writes resume**, keep the write block in place if recovery or validation fails. If the original primary is healthy and its data is safe to serve, fence the replacement and return traffic to the original primary. Otherwise, preserve both copies, escalate the outage, and recover the missing WAL or obtain incident-lead approval for a different recovery point with a documented data-loss estimate.
- **After production writes resume**, fence writes again if cutover fails. Preserve changes made on the replacement and reconcile them before any switch back.
- After a full-cluster cutover, re-establish HA and replication against the new primary, start a fresh pgBackRest backup, and verify its completion and the next scheduled 02:00 backup. Record restore and WAL replay durations for the next incident.
