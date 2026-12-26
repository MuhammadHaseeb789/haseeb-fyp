"""The cloud copy of the greenhouse dataset (Cloudflare R2), brought to this computer.

The Raspberry Pi uploads its folder (data/<year>/<month>/<day>/sensor_data.csv
and images/<year>/<month>/<day>/img_*.jpg) to an R2 bucket. This module reads
that bucket and keeps a copy of what the application needs in its own folder,
app_data/cloud/, laid out like the Pi's folder:

  sensor files   every day file that is new or has changed since the last check
                 (they are small: a day is about 50 kB)
  photos         chosen by the [cloud] photos setting in config.toml:
                   "flowers"  (default) the photos flower counting reads, one per
                              15 minutes between 09:00 and 16:00, for every day,
                              plus every photo of the last `recent_days` days
                   "recent"   only every photo of the last `recent_days` days
                   "all"      every photo (about 170 MB a day)
                   "none"     no photos
                 Photos already in the local dataset folder are never downloaded.

The importer reads app_data/cloud/data next to the local dataset, so readings
logged while this computer was off arrive when it next starts (or when the
check that runs every `interval_minutes` finds them). The local dataset folder
is never written to.

Only reading is needed: give the application an R2 API token with "Object
Read" permission for the bucket. The keys are read from environment variables
or the project's .env file (never from config.toml, the database or a log):

  R2_ACCOUNT_ID          the Cloudflare account ID (or R2_ENDPOINT, the full
                         https://<account>.r2.cloudflarestorage.com address)
  R2_ACCESS_KEY_ID       the token's Access Key ID
  R2_SECRET_ACCESS_KEY   the token's Secret Access Key
  R2_BUCKET              the bucket name (may also be set in config.toml)

R2 speaks the S3 protocol; requests are signed here with AWS Signature
Version 4, so no extra package is needed. A check costs a handful of list
requests, well inside R2's free monthly allowance.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import time
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests

from ..live.credentials import ENV_FILE_NAME, read_env_file

CLOUD_FOLDER = "cloud"
STATE_FILE = "state.json"
IMAGE_INDEX_FILE = "images_in_cloud.txt"
SENSOR_FILE = "sensor_data.csv"
REGION, SERVICE = "auto", "s3"
EMPTY_HASH = hashlib.sha256(b"").hexdigest()
S3_NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
PHOTO_MODES = ("flowers", "recent", "all", "none")
DAY_PATH = re.compile(r"(\d{4})/(\d{2})/(\d{2})/")
PHOTO_TIME = re.compile(r"(\d{8})_(\d{6})")
FLOWER_HOURS = (9, 16)          # the photos flower counting reads (analysis/yield_model.py)
FLOWER_EVERY_MINUTES = 15

ACCOUNT_KEY, ENDPOINT_KEY = "R2_ACCOUNT_ID", "R2_ENDPOINT"
ACCESS_KEY, SECRET_KEY, BUCKET_KEY = "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"


class CloudError(Exception):
    """The cloud copy could not be read; the message is safe to show (no keys)."""


@dataclass(frozen=True)
class CloudConfig:
    endpoint: str
    bucket: str
    access_key: str
    secret_key: str = field(repr=False)
    prefix: str | None = None       # where the Pi's folder starts in the bucket; None = find it
    photos: str = "flowers"
    recent_days: int = 2
    interval_minutes: float = 30.0
    max_photos_per_check: int = 400

    def __repr__(self) -> str:                      # never shows the secret
        return f"CloudConfig(endpoint={self.endpoint!r}, bucket={self.bucket!r}, photos={self.photos!r})"


def load_cloud_config(project_root: Path, options: dict | None = None,
                      environment: dict | None = None) -> CloudConfig | None:
    """The cloud settings, or None when no R2 keys are set up."""
    options = dict(options or {})
    environment = os.environ if environment is None else environment
    file_values = read_env_file(Path(project_root) / ENV_FILE_NAME)

    def get(key: str) -> str:
        return (environment.get(key) or file_values.get(key) or "").strip()

    if options.get("enabled") is False:
        return None
    access, secret = get(ACCESS_KEY), get(SECRET_KEY)
    bucket = str(options.get("bucket") or get(BUCKET_KEY)).strip()
    endpoint = get(ENDPOINT_KEY)
    account = get(ACCOUNT_KEY)
    if not endpoint and account:
        endpoint = f"https://{account}.r2.cloudflarestorage.com"
    if not (access and secret and bucket and endpoint):
        return None
    photos = str(options.get("photos", "flowers")).lower()
    if photos not in PHOTO_MODES:
        raise ValueError(f"[cloud] photos must be one of {', '.join(PHOTO_MODES)}, not {photos!r}")
    prefix = options.get("prefix")
    return CloudConfig(endpoint=endpoint.rstrip("/"), bucket=bucket, access_key=access, secret_key=secret,
                       prefix=None if prefix in (None, "") else str(prefix).strip("/") + "/",
                       photos=photos, recent_days=int(options.get("recent_days", 2)),
                       interval_minutes=float(options.get("interval_minutes", 30)),
                       max_photos_per_check=int(options.get("max_photos_per_check", 400)))


# ---- AWS Signature Version 4 --------------------------------------------------------------

def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).digest()


def canonical_query(params: dict[str, str]) -> str:
    return "&".join(f"{quote(str(k), safe='-_.~')}={quote(str(v), safe='-_.~')}"
                    for k, v in sorted(params.items()))


def sign(method: str, host: str, path: str, params: dict[str, str], access_key: str, secret_key: str,
         now: datetime, payload_hash: str = EMPTY_HASH, region: str = REGION,
         service: str = SERVICE, extra_headers: dict[str, str] | None = None) -> dict[str, str]:
    """The headers that sign one request (Authorization, x-amz-date, ...)."""
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    headers = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    for key, value in (extra_headers or {}).items():
        headers[key.lower()] = value
    names = sorted(headers)
    canonical_headers = "".join(f"{name}:{' '.join(str(headers[name]).split())}\n" for name in names)
    signed = ";".join(names)
    canonical = "\n".join([method, quote(path, safe="/-_.~"), canonical_query(params),
                           canonical_headers, signed, payload_hash])
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope,
                         hashlib.sha256(canonical.encode("utf-8")).hexdigest()])
    key = _hmac(_hmac(_hmac(_hmac(("AWS4" + secret_key).encode("utf-8"), day), region), service),
                "aws4_request")
    signature = hmac.new(key, to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    out = {name: headers[name] for name in names if name != "host"}
    out["Authorization"] = (f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
                            f"SignedHeaders={signed}, Signature={signature}")
    return out


# ---- a read-only S3 client -----------------------------------------------------------------

@dataclass(frozen=True)
class RemoteFile:
    key: str
    size: int
    etag: str


def parse_listing(xml_text: str) -> tuple[list[RemoteFile], list[str], str | None]:
    """(files, common prefixes, continuation token or None) from a ListObjectsV2 answer."""
    root = ElementTree.fromstring(xml_text)

    def find(node, name):
        found = node.find(S3_NS + name)
        return found if found is not None else node.find(name)

    def findall(node, name):
        return node.findall(S3_NS + name) or node.findall(name)

    files = []
    for item in findall(root, "Contents"):
        key = find(item, "Key").text or ""
        size = int(find(item, "Size").text or 0)
        etag_node = find(item, "ETag")
        files.append(RemoteFile(key, size, (etag_node.text or "").strip('"') if etag_node is not None else ""))
    prefixes = [find(p, "Prefix").text or "" for p in findall(root, "CommonPrefixes")]
    truncated = find(root, "IsTruncated")
    token = find(root, "NextContinuationToken")
    more = truncated is not None and (truncated.text or "").lower() == "true"
    return files, prefixes, (token.text if more and token is not None else None)


class R2Client:
    def __init__(self, config: CloudConfig, http=None, timeout: float = 15.0):
        self.config = config
        self.http = http or requests.Session()
        self.timeout = timeout
        match = re.match(r"https?://([^/]+)", config.endpoint)
        if not match:
            raise CloudError("The R2 endpoint is not a web address.")
        self.host = match.group(1)
        self.requests = 0

    def _request(self, path: str, params: dict[str, str], stream: bool = False):
        headers = sign("GET", self.host, path, params, self.config.access_key, self.config.secret_key,
                       datetime.now(timezone.utc))
        query = canonical_query(params)
        url = f"{self.config.endpoint}{quote(path, safe='/-_.~')}" + (f"?{query}" if query else "")
        self.requests += 1
        try:
            answer = self.http.get(url, headers=headers, timeout=self.timeout, stream=stream)
        except requests.RequestException as error:
            raise CloudError(f"The cloud copy could not be reached ({type(error).__name__}).") from None
        if answer.status_code in (401, 403):
            raise CloudError("R2 refused the access key. Check R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY, "
                             "and that the token may read this bucket.")
        if answer.status_code == 404:
            raise CloudError(f"R2 has no bucket or file at {path}.")
        if answer.status_code >= 400:
            raise CloudError(f"R2 answered with error {answer.status_code}.")
        return answer

    def list(self, prefix: str = "", delimiter: str | None = None) -> tuple[list[RemoteFile], list[str]]:
        files, prefixes, token = [], [], None
        while True:
            params = {"list-type": "2", "prefix": prefix}
            if delimiter:
                params["delimiter"] = delimiter
            if token:
                params["continuation-token"] = token
            answer = self._request(f"/{self.config.bucket}", params)
            got, common, token = parse_listing(answer.text)
            files += got
            prefixes += common
            if not token:
                return files, prefixes

    def download(self, key: str, target: Path) -> int:
        """Save one object to target (written to a temporary file first). Returns bytes."""
        answer = self._request(f"/{self.config.bucket}/{key}", {}, stream=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(target.name + ".part")
        size = 0
        with temporary.open("wb") as handle:
            for chunk in answer.iter_content(1 << 16):
                handle.write(chunk)
                size += len(chunk)
        os.replace(temporary, target)
        return size


# ---- keeping the local copy ------------------------------------------------------------------

@dataclass
class SyncReport:
    sensor_files: int = 0               # day files downloaded
    photos: int = 0                     # photos downloaded
    bytes: int = 0
    requests: int = 0
    newest_day: str = ""                # the newest day file in the cloud, YYYY/MM/DD
    photos_waiting: int = 0             # photos still to download (next check)
    error: str = ""

    @property
    def changed(self) -> bool:
        return self.sensor_files > 0


def cloud_folder(app_data: Path) -> Path:
    return Path(app_data) / CLOUD_FOLDER


def day_of(key: str) -> str | None:
    match = DAY_PATH.search(key)
    return "/".join(match.groups()) if match else None


def flower_photos(names: list[str]) -> list[str]:
    """Of one day's photo names, the first in each 15-minute slot between 09:00 and 16:00."""
    chosen, seen = [], set()
    for name in sorted(names):
        match = PHOTO_TIME.search(name.rsplit("/", 1)[-1])
        if not match:
            continue
        hhmmss = match.group(2)
        hour, minute = int(hhmmss[:2]), int(hhmmss[2:4])
        if not FLOWER_HOURS[0] <= hour < FLOWER_HOURS[1]:
            continue
        slot = (hour, minute // FLOWER_EVERY_MINUTES)
        if slot not in seen:
            seen.add(slot)
            chosen.append(name)
    return chosen


class CloudSync:
    """Keeps app_data/cloud up to date with the bucket."""

    def __init__(self, config: CloudConfig, app_data: Path, image_root: Path | None = None,
                 client: R2Client | None = None, today=None):
        self.config = config
        self.folder = cloud_folder(app_data)
        self.image_root = Path(image_root) if image_root else None
        self.client = client or R2Client(config)
        self.today = today or (lambda: datetime.now().strftime("%Y/%m/%d"))
        self.state = self._load_state()

    # -- state ---------------------------------------------------------------
    def _load_state(self) -> dict:
        try:
            return json.loads((self.folder / STATE_FILE).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _save_state(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / STATE_FILE
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state, indent=1, sort_keys=True), encoding="utf-8")
        os.replace(temporary, path)

    # -- where the Pi's folder starts ----------------------------------------
    def base(self) -> str:
        """The bucket prefix that holds data/ and images/ ("" for the bucket's top)."""
        if self.config.prefix is not None:
            return self.config.prefix
        if "base" in self.state:
            return self.state["base"]
        _, top = self.client.list("", "/")
        found = None
        if "data/" in top:
            found = ""
        else:
            for candidate in top[:20]:
                _, inner = self.client.list(candidate, "/")
                if candidate + "data/" in inner:
                    found = candidate
                    break
        if found is None:
            raise CloudError("No data/ folder found in the bucket. Set [cloud] prefix in config.toml to the "
                             "folder that holds data/ and images/.")
        self.state["base"] = found
        self._save_state()
        return found

    # -- sensor files ----------------------------------------------------------
    def sync_data(self, deadline: float | None = None) -> SyncReport:
        report = SyncReport()
        start_requests = self.client.requests
        try:
            base = self.base()
            files, _ = self.client.list(base + "data/")
            known = self.state.setdefault("files", {})
            days = []
            for item in sorted(files, key=lambda f: f.key):
                if not item.key.endswith(SENSOR_FILE):
                    continue
                relative = item.key[len(base):]
                day = day_of(relative)
                if day:
                    days.append(day)
                target = self.folder / relative
                if known.get(relative) == item.etag and target.is_file() and target.stat().st_size == item.size:
                    continue
                if deadline is not None and time.monotonic() > deadline:
                    break
                report.bytes += self.client.download(item.key, target)
                known[relative] = item.etag
                report.sensor_files += 1
            report.newest_day = max(days) if days else ""
            self.state["days"] = sorted(set(days))
            self.state["checked"] = datetime.now().isoformat(timespec="seconds")
            self.state["newest_day"] = report.newest_day
            self._save_state()
        except CloudError as error:
            report.error = str(error)
        report.requests = self.client.requests - start_requests
        return report

    # -- photos ------------------------------------------------------------------
    def _have_locally(self, relative: str) -> bool:
        if self.image_root is not None:
            inside = relative.split("/", 1)[1] if relative.startswith("images/") else relative
            for candidate in (self.image_root / relative, self.image_root / inside):
                if candidate.is_file():
                    return True
        return (self.folder / relative).is_file()

    def _day_photos(self, base: str, day: str) -> list[str]:
        """The photo paths (relative to the Pi's folder) of one day; finished days are remembered."""
        listed = self.state.setdefault("photo_days", {})
        if day in listed:
            return listed[day]
        files, _ = self.client.list(f"{base}images/{day}/")
        names = sorted(f.key[len(base):] for f in files if f.key.lower().endswith((".jpg", ".jpeg")))
        if day < self.today_minus(1):            # a day that is over cannot change any more
            listed[day] = names
        return names

    def today_minus(self, days: int) -> str:
        moment = datetime.strptime(self.today(), "%Y/%m/%d").toordinal() - days
        return datetime.fromordinal(moment).strftime("%Y/%m/%d")

    def sync_photos(self, deadline: float | None = None) -> SyncReport:
        report = SyncReport()
        mode = self.config.photos
        if mode == "none":
            return report
        start_requests = self.client.requests
        try:
            base = self.base()
            days = self.state.get("days") or []
            recent_from = self.today_minus(max(self.config.recent_days - 1, 0))
            index: set[str] = set()
            wanted: list[str] = []
            for day in sorted(days, reverse=True):          # newest days first
                names = self._day_photos(base, day)
                index.update(names)
                if mode == "all" or day >= recent_from:
                    pick = names
                elif mode == "flowers":
                    pick = flower_photos(names)
                else:
                    pick = []
                wanted += [name for name in pick if not self._have_locally(name)]
            self.state["photos_listed"] = datetime.now().isoformat(timespec="seconds")
            self._save_state()
            (self.folder / IMAGE_INDEX_FILE).write_text("\n".join(sorted(index)), encoding="utf-8")
            for name in wanted:
                if report.photos >= self.config.max_photos_per_check or \
                        (deadline is not None and time.monotonic() > deadline):
                    break
                report.bytes += self.client.download(base + name, self.folder / name)
                report.photos += 1
            report.photos_waiting = len(wanted) - report.photos
        except CloudError as error:
            report.error = str(error)
        report.requests = self.client.requests - start_requests
        return report


def images_in_cloud(app_data: Path) -> set[str]:
    """Photo paths ("images/2026/12/20/img_...jpg") the last check saw in the bucket."""
    try:
        text = (cloud_folder(app_data) / IMAGE_INDEX_FILE).read_text(encoding="utf-8")
    except OSError:
        return set()
    return {line.strip() for line in text.splitlines() if line.strip()}


def sync_at_start(settings, seconds: float = 20.0) -> SyncReport | None:
    """Bring the newest sensor files down before the data is loaded (photos follow later,
    in the background). Returns None when no cloud copy is set up."""
    try:
        config = load_cloud_config(settings.project_root, dict(settings.cloud))
    except ValueError as error:
        return SyncReport(error=str(error))
    if config is None:
        return None
    try:
        sync = CloudSync(config, settings.app_data, settings.image_root)
    except CloudError as error:
        return SyncReport(error=str(error))
    return sync.sync_data(deadline=time.monotonic() + seconds)
