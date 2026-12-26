"""Tests for the cloud copy (Cloudflare R2): signing, listing, which files are
downloaded, and how the downloaded data joins the local dataset."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest

from buckwheat_twin.data import cloud, load_sensor_data
from buckwheat_twin.data.photos import PHOTO_IN_CLOUD, PHOTO_MISSING, PHOTO_OK, link_photos

from conftest import HEADER as CSV_HEADER, synthetic_row

KEY, SECRET = "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"


def _config(**changes) -> cloud.CloudConfig:
    values = dict(endpoint="https://account.r2.cloudflarestorage.com", bucket="greenhouse",
                  access_key=KEY, secret_key=SECRET)
    values.update(changes)
    return cloud.CloudConfig(**values)


# ---- signing ------------------------------------------------------------------------------

def test_signature_matches_the_aws_example():
    """AWS's published Signature Version 4 example (GET object with a Range header)."""
    headers = cloud.sign("GET", "examplebucket.s3.amazonaws.com", "/test.txt", {}, KEY, SECRET,
                         datetime(2013, 5, 24, tzinfo=timezone.utc), region="us-east-1",
                         extra_headers={"range": "bytes=0-9"})
    assert headers["Authorization"].endswith(
        "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")


def test_signature_matches_botocore_for_a_listing(monkeypatch):
    botocore = pytest.importorskip("botocore")
    from botocore import auth
    from botocore.awsrequest import AWSRequest
    from botocore.credentials import Credentials

    when = datetime(2026, 12, 26, 6, 30, 5, tzinfo=timezone.utc)
    monkeypatch.setattr(auth, "get_current_datetime", lambda *a, **k: when.replace(tzinfo=None))
    params = {"list-type": "2", "prefix": "pi/data/2026/12/", "delimiter": "/",
              "continuation-token": "1ab+c/d=="}
    url = f"https://acct.r2.cloudflarestorage.com/greenhouse?{cloud.canonical_query(params)}"
    request = AWSRequest(method="GET", url=url,
                         headers={"x-amz-content-sha256": cloud.EMPTY_HASH})
    auth.SigV4Auth(Credentials(KEY, SECRET), "s3", "auto").add_auth(request)
    ours = cloud.sign("GET", "acct.r2.cloudflarestorage.com", "/greenhouse", params, KEY, SECRET, when)
    assert ours["Authorization"].split("Signature=")[1] == \
        request.headers["Authorization"].split("Signature=")[1]
    assert botocore is not None


def test_the_secret_is_never_shown(tmp_path):
    (tmp_path / ".env").write_text("R2_ACCOUNT_ID=abc\nR2_ACCESS_KEY_ID=key\nR2_SECRET_ACCESS_KEY=very-secret\n"
                                   "R2_BUCKET=greenhouse\n", encoding="utf-8")
    config = cloud.load_cloud_config(tmp_path, {}, environment={})
    assert config.endpoint == "https://abc.r2.cloudflarestorage.com" and config.bucket == "greenhouse"
    assert "very-secret" not in repr(config)
    assert cloud.load_cloud_config(tmp_path, {"enabled": False}, environment={}) is None
    assert cloud.load_cloud_config(tmp_path / "nothing", {}, environment={}) is None
    with pytest.raises(ValueError):
        cloud.load_cloud_config(tmp_path, {"photos": "some"}, environment={})


def test_listing_is_read_with_its_continuation():
    xml = ("<?xml version='1.0'?><ListBucketResult xmlns='http://s3.amazonaws.com/doc/2006-03-01/'>"
           "<IsTruncated>true</IsTruncated><NextContinuationToken>tok</NextContinuationToken>"
           "<Contents><Key>data/2026/12/25/sensor_data.csv</Key><Size>51234</Size><ETag>\"abc\"</ETag></Contents>"
           "<CommonPrefixes><Prefix>images/</Prefix></CommonPrefixes></ListBucketResult>")
    files, prefixes, token = cloud.parse_listing(xml)
    assert files == [cloud.RemoteFile("data/2026/12/25/sensor_data.csv", 51234, "abc")]
    assert prefixes == ["images/"] and token == "tok"


def test_flower_photos_are_one_per_quarter_hour_at_midday():
    names = [f"images/2026/12/25/img_20261225_{h:02d}{m:02d}00.jpg" for h in range(24) for m in range(0, 60, 5)]
    chosen = cloud.flower_photos(names)
    assert len(chosen) == 7 * 4
    assert chosen[0].endswith("_090000.jpg") and chosen[-1].endswith("_154500.jpg")


# ---- the copy ---------------------------------------------------------------------------------

class FakeBucket:
    """A stand-in for R2: a dict of key -> bytes."""

    def __init__(self, objects: dict[str, bytes]):
        self.objects = objects
        self.requests = 0
        self.downloads: list[str] = []

    def list(self, prefix="", delimiter=None):
        self.requests += 1
        keys = sorted(k for k in self.objects if k.startswith(prefix))
        if not delimiter:
            return [cloud.RemoteFile(k, len(self.objects[k]), str(hash(self.objects[k]))) for k in keys], []
        files, prefixes = [], []
        for k in keys:
            rest = k[len(prefix):]
            if delimiter in rest:
                p = prefix + rest.split(delimiter)[0] + delimiter
                if p not in prefixes:
                    prefixes.append(p)
            else:
                files.append(cloud.RemoteFile(k, len(self.objects[k]), str(hash(self.objects[k]))))
        return files, prefixes

    def download(self, key, target: Path):
        self.requests += 1
        self.downloads.append(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.objects[key])
        return len(self.objects[key])


HEADER = CSV_HEADER + "\n"


def _day(day: str, times: list[str]) -> bytes:
    return (HEADER + "".join(synthetic_row(f"{day} {t}") + "\n" for t in times)).encode()


def test_new_and_grown_day_files_are_downloaded_once(tmp_path):
    bucket = FakeBucket({
        "pi/data/2026/12/24/sensor_data.csv": _day("2026-12-24", ["10:00:00", "10:05:00"]),
        "pi/data/2026/12/25/sensor_data.csv": _day("2026-12-25", ["10:00:00"]),
        "pi/images/2026/12/25/img_20261225_100000.jpg": b"jpeg",
    })
    sync = cloud.CloudSync(_config(), tmp_path / "app_data", client=bucket, today=lambda: "2026/12/25")
    first = sync.sync_data()
    assert first.error == "" and first.sensor_files == 2 and first.newest_day == "2026/12/25"
    assert sync.base() == "pi/"
    assert (tmp_path / "app_data/cloud/data/2026/12/25/sensor_data.csv").is_file()
    again = sync.sync_data()
    assert again.sensor_files == 0
    bucket.objects["pi/data/2026/12/25/sensor_data.csv"] = _day("2026-12-25", ["10:00:00", "10:05:00"])
    grown = sync.sync_data()
    assert grown.sensor_files == 1 and grown.changed


def test_photos_follow_the_setting_and_skip_local_ones(tmp_path):
    objects = {"data/2026/12/24/sensor_data.csv": _day("2026-12-24", ["10:00:00"]),
               "data/2026/12/25/sensor_data.csv": _day("2026-12-25", ["10:00:00"])}
    for day in ("20261224", "20261225"):
        for hhmm in ("0700", "0900", "0905", "0915", "1200", "2300"):
            objects[f"images/{day[:4]}/{day[4:6]}/{day[6:]}/img_{day}_{hhmm}00.jpg"] = b"x"
    local = tmp_path / "dataset" / "images" / "2026" / "12" / "24"
    local.mkdir(parents=True)
    (local / "img_20261224_090000.jpg").write_bytes(b"already here")
    bucket = FakeBucket(objects)
    sync = cloud.CloudSync(_config(recent_days=1), tmp_path / "app_data", tmp_path / "dataset" / "images",
                           client=bucket, today=lambda: "2026/12/25")
    sync.sync_data()
    report = sync.sync_photos()
    got = sorted(k.rsplit("/", 1)[1] for k in bucket.downloads if k.startswith("images/"))
    # today: every photo; yesterday: the midday quarter-hours not already on disk
    assert got == ["img_20261224_091500.jpg", "img_20261224_120000.jpg",
                   "img_20261225_070000.jpg", "img_20261225_090000.jpg", "img_20261225_090500.jpg",
                   "img_20261225_091500.jpg", "img_20261225_120000.jpg", "img_20261225_230000.jpg"]
    assert report.photos == 8 and report.photos_waiting == 0
    assert len(cloud.images_in_cloud(tmp_path / "app_data")) == 12


def test_downloaded_days_join_the_dataset_and_photos_are_found(tmp_path, write_day):
    write_day("2026-12-24", [synthetic_row("2026-12-24 10:00:00", image="images/2026/12/24/a.jpg")])
    sensor_root = write_day.root
    copy = tmp_path / "app_data" / "cloud"
    target = copy / "data/2026/12/24/sensor_data.csv"
    target.parent.mkdir(parents=True)
    rows = [synthetic_row("2026-12-24 10:00:00", image="images/2026/12/24/a.jpg"),
            synthetic_row("2026-12-24 10:05:00", image="images/2026/12/24/b.jpg")]
    target.write_text(HEADER + "\n".join(rows) + "\n")
    newer = copy / "data/2026/12/25/sensor_data.csv"
    newer.parent.mkdir(parents=True)
    newer.write_text(HEADER + synthetic_row("2026-12-25 09:00:00", image="images/2026/12/25/c.jpg") + "\n")
    result = load_sensor_data(sensor_root, [copy / "data"])
    assert list(result.readings["timestamp"]) == [pd.Timestamp("2026-12-24 10:00"),
                                                  pd.Timestamp("2026-12-24 10:05"),
                                                  pd.Timestamp("2026-12-25 09:00")]
    (copy / "images/2026/12/24").mkdir(parents=True)
    (copy / "images/2026/12/24/b.jpg").write_bytes(b"jpeg")
    photos = link_photos(result.readings, tmp_path / "dataset" / "images", [copy],
                         {"images/2026/12/25/c.jpg"})
    assert list(photos["photo_status"]) == [PHOTO_MISSING, PHOTO_OK, PHOTO_IN_CLOUD]
