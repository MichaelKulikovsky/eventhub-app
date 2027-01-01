import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

sys.path.insert(0, str(Path(__file__).parent.parent))
import backup  # noqa: E402

BUCKET = "test-backups"
SECRET_URI = "mongodb://user:s3cret@db:27017"


@pytest.fixture
def s3(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-central-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("BACKUP_BUCKET", BUCKET)
    monkeypatch.setenv("MONGO_URI", SECRET_URI)
    with mock_aws():
        client = boto3.client("s3")
        client.create_bucket(
            Bucket=BUCKET,
            CreateBucketConfiguration={"LocationConstraint": "eu-central-1"},
        )
        yield client


@pytest.fixture
def mongodump(monkeypatch):
    """Replace mongodump with a stub that records its arguments and writes a file."""
    calls = []

    def fake_run(command, check):
        options = dict(part.lstrip("-").split("=", 1) for part in command[1:] if "=" in part)
        config = Path(options["config"])
        calls.append((command, config.read_text(), config.stat().st_mode & 0o777))
        Path(options["archive"]).write_bytes(b"dump")

    monkeypatch.setattr(backup.subprocess, "run", fake_run)
    return calls


def keys(s3):
    return [item["Key"] for item in s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])]


def add_backups(s3, count):
    names = [backup.backup_key("eventhub", datetime(2026, 1, day, tzinfo=UTC))
             for day in range(1, count + 1)]
    for name in names:
        s3.put_object(Bucket=BUCKET, Key=name, Body=b"old")
    return names


def test_uploads_dump_with_date_in_name(s3, mongodump):
    assert backup.main() == 0
    (key,) = keys(s3)
    assert key.startswith(f"eventhub-{datetime.now(UTC):%Y-%m-%d}T")
    assert s3.get_object(Bucket=BUCKET, Key=key)["Body"].read() == b"dump"


def test_keeps_only_the_newest_seven(s3, mongodump):
    old = add_backups(s3, 9)
    assert backup.main() == 0
    remaining = keys(s3)
    assert len(remaining) == 7
    assert remaining[:6] == old[3:]


def test_leaves_other_files_alone(s3, mongodump):
    s3.put_object(Bucket=BUCKET, Key="eventhub-notes.txt", Body=b"x")
    s3.put_object(Bucket=BUCKET, Key="another-file", Body=b"x")
    add_backups(s3, 8)
    assert backup.main() == 0
    assert {"eventhub-notes.txt", "another-file"} <= set(keys(s3))


def test_failed_dump_uploads_and_deletes_nothing(s3, monkeypatch):
    old = add_backups(s3, 9)

    def fail(command, check):
        raise subprocess.CalledProcessError(1, command)

    monkeypatch.setattr(backup.subprocess, "run", fail)
    assert backup.main() == 1
    assert keys(s3) == old


def test_failed_upload_deletes_nothing(s3, mongodump, monkeypatch):
    old = add_backups(s3, 9)
    monkeypatch.setenv("BACKUP_BUCKET", "missing-bucket")
    assert backup.main() == 1
    assert keys(s3) == old


def test_password_is_not_on_the_command_line(s3, mongodump):
    assert backup.main() == 0
    command, config, mode = mongodump[0]
    assert "s3cret" not in " ".join(command)
    assert SECRET_URI in config
    assert mode == 0o600


def test_missing_bucket_setting_fails(s3, mongodump, monkeypatch):
    monkeypatch.delenv("BACKUP_BUCKET")
    assert backup.main() == 1
    assert mongodump == []


def test_rejects_keeping_zero_backups(s3, mongodump, monkeypatch):
    old = add_backups(s3, 2)
    monkeypatch.setenv("BACKUP_KEEP", "0")
    assert backup.main() == 1
    assert keys(s3) == old
