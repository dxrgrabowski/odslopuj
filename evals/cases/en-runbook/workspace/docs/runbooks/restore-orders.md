# Runbook: restoring the orders database

## Overview

This runbook provides a comprehensive guide to restoring the orders database from a backup. PostgreSQL is a powerful open-source relational database, and having a reliable restore procedure is an essential part of any robust disaster recovery strategy. Please read the entire document carefully before you begin.

## When to use this runbook

Use it when the orders database is lost or corrupted. Do not use it for a slow database: see `docs/runbooks/slow-queries.md`. The restore takes about 40 minutes. Orders are rejected for that time.

## Prerequisites

Before proceeding, please ensure that you have the following in place:

- Access to the `prod-db` host with `sudo`
- The backup key from the on-call safe
- Approval from the on-call manager

## Step-by-step procedure

### Step 1: Stop the order service

First of all, we need to stop the order service. This is important because it ensures that no new orders are written while the restore is in progress.

```bash
sudo systemctl stop orders
```

### Step 2: Restore the backup

**Warning: this deletes the current data directory. Make sure that step 1 is finished.**

Now that the service has been stopped, we can simply proceed with restoring the backup. This step leverages pgBackRest, which is a reliable backup tool, to restore the latest backup along with the archived WAL.

```bash
sudo -u postgres pgbackrest --stanza=orders --delta restore
```

### Step 3: Start PostgreSQL and check the data

Once the restore is complete, simply start PostgreSQL and verify that everything is working as expected.

```bash
sudo systemctl start postgresql
sudo -u postgres psql orders -c "select max(created_at) from orders"
```

The result should be no older than 5 minutes before the failure. If it is older, do not continue. Call the database team (extension 4417).

### Step 4: Start the order service

Finally, once you have verified the data, you can go ahead and start the order service again.

```bash
sudo systemctl start orders
```

## Conclusion

By following the steps outlined above, you should now have a fully restored orders database. Remember that regular testing of your restore procedure is key to ensuring long-term reliability.
