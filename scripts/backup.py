"""Back up MongoDB to S3 and keep only the newest backups.

Settings come from environment variables:
  MONGO_URI      connection string
  MONGO_DB       database to back up (default: eventhub)
  BACKUP_BUCKET  target S3 bucket (required)
  BACKUP_KEEP    how many backups to keep (default: 7)

AWS credentials are found by boto3, on the server through its IAM role.
Restore with: mongorestore --uri <uri> --archive=<file> --gzip --drop
"""

import json
import logging
import os
import re
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import boto3

log = logging.getLogger("backup")


def dump_database(uri, database, target):
    """Write a compressed dump of the database to the target file."""
    # The URI can hold a password, so it goes in a private file and not on the
    # command line, where other processes could read it.
    config = target.with_name("mongodump.yaml")
    config.touch(mode=0o600)
    config.write_text(f"uri: {json.dumps(uri)}\n")
    subprocess.run(
        ["mongodump", f"--config={config}", f"--db={database}", f"--archive={target}", "--gzip"],
        check=True,
    )


def backup_key(database, now):
    # This format sorts by name in the same order as by date
    return f"{database}-{now:%Y-%m-%dT%H-%M-%SZ}.archive.gz"


def delete_old_backups(s3, bucket, database, keep):
    """Delete all but the newest backups. Other files in the bucket are left alone."""
    pattern = re.compile(
        re.escape(database) + r"-\d{4}-\d{2}-\d{2}T\d{2}-\d{2}-\d{2}Z\.archive\.gz"
    )
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{database}-")
    keys = [item["Key"] for page in pages for item in page.get("Contents", [])]
    backups = sorted((key for key in keys if pattern.fullmatch(key)), reverse=True)
    for key in backups[keep:]:
        s3.delete_object(Bucket=bucket, Key=key)
        log.info("Deleted old backup %s", key)


def run():
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    database = os.environ.get("MONGO_DB", "eventhub")
    bucket = os.environ["BACKUP_BUCKET"]
    keep = int(os.environ.get("BACKUP_KEEP", "7"))
    if keep < 1:
        raise ValueError("BACKUP_KEEP must be at least 1")

    s3 = boto3.client("s3")
    key = backup_key(database, datetime.now(UTC))
    with tempfile.TemporaryDirectory() as folder:
        dump = Path(folder) / key
        dump_database(uri, database, dump)
        s3.upload_file(str(dump), bucket, key)
        log.info("Uploaded s3://%s/%s (%d bytes)", bucket, key, dump.stat().st_size)

    # Runs only after a successful upload, so a failure never costs an old backup
    delete_old_backups(s3, bucket, database, keep)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        run()
    except KeyError as error:
        log.error("Missing environment variable %s", error)
        return 1
    except Exception:
        log.exception("Backup failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
