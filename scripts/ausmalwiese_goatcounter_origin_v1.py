#!/usr/bin/env python3
"""Private, socket-activated origin-request collector. No public/TCP listener.

Runtime requires separately authorized installation, a verified peer binding and
the existing systemd count-only credential. Check mode reads public source only.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import pwd
import re
import signal
import socket
import stat
import struct
import threading
import time

SOCKET_PATH = "/run/ausmalwiese-pageview/origin.sock"
INSTALL_ROOT = Path("/usr/local/libexec/ausmalwiese-goatcounter-v1")
PEER_PATH = INSTALL_ROOT / "origin-peer.json"
CATALOG_PATH = Path("/srv/coloring-pages-content/public/catalog.json")
SERVICE_USER = "ausmalwiese-pageview"
MAX_HEADER = 512
MAX_CATALOG = 8 * 1024 * 1024
MAX_ACTIVE = 4
REQUEST_SECONDS = 0.2
BACKEND_SECONDS = 0.15
BACKEND = ("127.0.0.1", 9194)
ID_RE = re.compile(r"[0-9]{7}\Z")
BODY_RE = re.compile(rb'\{"page_id":"([0-9]{7})"\}\Z')
EXPECTED_HEADERS = {b"host": b"origin-counter.invalid", b"content-type": b"application/json",
                    b"content-length": b"21", b"connection": b"close"}


class Stop(ValueError):
    """Fixed error class only; never include source request or secret text."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Stop("DUPLICATE_KEY")
        result[key] = value
    return result


def read_regular(path: Path, maximum: int, *, root_owned=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= maximum:
            raise Stop("FILE_SHAPE")
        if root_owned and (info.st_uid != 0 or info.st_mode & 0o022):
            raise Stop("FILE_OWNER_MODE")
        data = handle.read(maximum + 1)
        if len(data) != info.st_size:
            raise Stop("FILE_CHANGED")
        return data


def parse_peer(data: bytes):
    obj = json.loads(data, object_pairs_hook=unique_object)
    if not isinstance(obj, dict) or set(obj) != {"schema", "uid", "gid"}:
        raise Stop("PEER_SCHEMA")
    if obj["schema"] != "ausmalwiese.origin-peer.v1":
        raise Stop("PEER_SCHEMA")
    for key in ("uid", "gid"):
        if type(obj[key]) is not int or not 1 <= obj[key] < 2**32 - 1:
            raise Stop("PEER_ID")
    return obj["uid"], obj["gid"]


def visible_ids(catalog):
    if not isinstance(catalog, list):
        raise Stop("CATALOG_SHAPE")
    seen, allowed = set(), set()
    for entry in catalog:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise Stop("CATALOG_SHAPE")
        page_id = entry["id"]
        if page_id in seen:
            raise Stop("CATALOG_DUPLICATE")
        seen.add(page_id)
        if not ID_RE.fullmatch(page_id) or entry.get("hidden") is True or entry.get("visible") is False:
            continue
        pages = entry.get("pages")
        pages = pages if isinstance(pages, list) and pages else [entry]
        if all(isinstance(p, dict) and isinstance(p.get("preview"), str) and p["preview"]
               and isinstance(p.get("print"), str) and p["print"] for p in pages):
            allowed.add(page_id)
    return frozenset(allowed)


class Catalog:
    """Serialized bounded parse; atomic catalogue replacement invalidates cache.

    No stale fallback when current metadata/read/validation fails. The directory,
    not an individual inode, must remain visible through the service sandbox.
    """
    def __init__(self, path=CATALOG_PATH):
        self.path = path
        self.lock = threading.Lock()
        self.key = None
        self.ids = frozenset()

    def get(self):
        with self.lock:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as handle:
                info = os.fstat(handle.fileno())
                if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_CATALOG:
                    raise Stop("CATALOG_FILE")
                key = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
                if key != self.key:
                    self.key = None
                    self.ids = frozenset()
                    raw = handle.read(MAX_CATALOG + 1)
                    after = os.fstat(handle.fileno())
                    if (len(raw) != info.st_size or after.st_mtime_ns != info.st_mtime_ns
                            or after.st_ctime_ns != info.st_ctime_ns):
                        raise Stop("CATALOG_CHANGED")
                    ids = visible_ids(json.loads(raw, object_pairs_hook=unique_object))
                    self.ids, self.key = ids, key
                return self.ids


def remaining(deadline):
    value = deadline - time.monotonic()
    if value <= 0:
        raise Stop("DEADLINE")
    return value


def read_headers(conn, deadline, limit):
    data = b""
    while b"\r\n\r\n" not in data:
        conn.settimeout(remaining(deadline))
        chunk = conn.recv(min(256, limit + 4 + 21 - len(data)))
        if not chunk:
            raise Stop("TRUNCATED")
        data += chunk
        if len(data.split(b"\r\n\r\n", 1)[0]) > limit:
            raise Stop("HEADER_LIMIT")
    head, body = data.split(b"\r\n\r\n", 1)
    return head, body


def read_message(conn):
    deadline = time.monotonic() + REQUEST_SECONDS
    head, body = read_headers(conn, deadline, MAX_HEADER)
    lines = head.split(b"\r\n")
    if lines[0] != b"POST /internal/origin-count HTTP/1.0" or len(lines) != 5:
        raise Stop("WIRE_REQUEST")
    headers = {}
    for line in lines[1:]:
        key, sep, value = line.partition(b":")
        key = key.lower()
        if not sep or key in headers or key not in EXPECTED_HEADERS:
            raise Stop("WIRE_HEADERS")
        headers[key] = value.strip(b" \t")
    if headers != EXPECTED_HEADERS:
        raise Stop("WIRE_HEADERS")
    while len(body) < 21:
        conn.settimeout(remaining(deadline))
        chunk = conn.recv(22 - len(body))
        if not chunk:
            raise Stop("WIRE_BODY")
        body += chunk
    match = BODY_RE.fullmatch(body)
    if not match:
        raise Stop("WIRE_BODY")
    return match[1].decode("ascii")


def payload(page_id):
    if not isinstance(page_id, str) or not ID_RE.fullmatch(page_id):
        raise Stop("PAGE_ID")
    return json.dumps({"no_sessions": True,
                       "hits": [{"path": "/origin-detail-request/" + page_id}]},
                      separators=(",", ":")).encode("ascii")


def validate_token(raw):
    token = raw.strip()
    if not 16 <= len(token) <= 256 or any(b < 33 or b > 126 for b in token):
        raise Stop("CREDENTIAL_INVALID")
    return token


def send_once(page_id, token):
    _send_body_once(payload(page_id), token, b"goatcounter.ausmalwiese.invalid")


def _send_body_once(body, token, host):
    token = validate_token(token)
    headers = ((b"Host", host),
               (b"Authorization", b"Bearer " + token),
               (b"Content-Type", b"application/json"),
               (b"Connection", b"close"),
               (b"Content-Length", str(len(body)).encode()))
    request = (b"POST /api/v0/count HTTP/1.1\r\n"
               + b"\r\n".join(key + b": " + value for key, value in headers)
               + b"\r\n\r\n" + body)
    deadline = time.monotonic() + BACKEND_SECONDS
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conn:
        conn.settimeout(remaining(deadline))
        conn.connect(BACKEND)
        conn.settimeout(remaining(deadline))
        conn.sendall(request)
        head, _ = read_headers(conn, deadline, 4096)
        status = head.split(b"\r\n", 1)[0].split(b" ", 2)
        if len(status) < 2 or status[0] not in (b"HTTP/1.0", b"HTTP/1.1") or status[1] != b"202":
            raise Stop("BACKEND_NOT_ACCEPTED")
    # No redirects, retries, response-body buffering, proxy environment or logs.


class Collector:
    def __init__(self, listener, peer, catalog, sender):
        self.listener, self.peer = listener, peer
        self.catalog, self.sender = catalog, sender
        self.slots = threading.BoundedSemaphore(MAX_ACTIVE)
        self.stop = threading.Event()

    def process(self, conn):
        page_id = read_message(conn)
        if page_id not in self.catalog.get():
            raise Stop("UNPUBLISHED")
        self.sender(page_id)

    def handle(self, conn):
        try:
            self.process(conn)
            conn.settimeout(0.05)
            conn.sendall(b"HTTP/1.0 202 Accepted\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except Exception:
            # Includes uncertain backend delivery. Drop once; never log raw data.
            pass
        finally:
            conn.close()
            self.slots.release()

    def serve(self):
        self.listener.settimeout(0.1)
        while not self.stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except socket.timeout:
                continue
            try:
                _, uid, gid = struct.unpack("iII", conn.getsockopt(
                    socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("iII")))
                if (uid, gid) != self.peer or not self.slots.acquire(blocking=False):
                    conn.close()
                    continue
                try:
                    threading.Thread(target=self.handle, args=(conn,), daemon=True).start()
                except Exception:
                    self.slots.release()
                    raise
            except Exception:
                conn.close()
        # Do not shutdown()/unlink the socket owned by systemd.


# Dormant final-response protocol for coloring-pages #636. The current CLI and
# systemd units deliberately do not instantiate this variant. The peer must
# already be trusted to observe completed delivery, validate the original query,
# exclude bots/prefetch/owner requests and classify source/country without raw logs.
FINAL_ROUTE = b"/internal/origin-final-count"
FINAL_MAX_BODY = 512
# Reserved candidate vhost, NOT a provisioned site. Never target consent V1.
FINAL_BACKEND_HOST = b"goatcounter-origin.ausmalwiese.invalid"
FINAL_HOSTS = frozenset({"ausmalwiese.de", "www.ausmalwiese.de"})
FINAL_ROUTES = {
    "/": "/home", "/index.html": "/home", "/kita": "/kita",
    "/kita/herbst": "/kita/herbst",
    **{"/" + name: "/" + name for name in (
        "tiere", "fahrzeuge", "alphabet", "lernen", "figuren",
        "jahreszeiten", "essen-natur", "herbst")},
}
FINAL_SOURCES = {
    "google": "Google", "bing": "Bing", "duckduckgo": "DuckDuckGo",
    "instagram": "Instagram", "instagram-profile": "Instagram profile",
    "instagram-story": "Instagram story", "instagram-reel": "Instagram reel",
    "pinterest": "Pinterest", "internal": "Internal", "other": "Other",
}
FINAL_COUNTRIES = frozenset((
    "AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ "
    "BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ "
    "CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ "
    "DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR "
    "GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY "
    "HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP "
    "KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY "
    "MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ "
    "NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY "
    "QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ "
    "TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ "
    "VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW").split())
FINAL_STRINGS = frozenset({"host", "method", "path", "page_id", "source", "country"})
FINAL_FIELDS = FINAL_STRINGS | {"status", "html", "completed", "eligible"}


def read_final_message(conn):
    deadline = time.monotonic() + REQUEST_SECONDS
    head, body = read_headers(conn, deadline, MAX_HEADER)
    lines = head.split(b"\r\n")
    if lines[0] != b"POST " + FINAL_ROUTE + b" HTTP/1.0" or len(lines) != 5:
        raise Stop("FINAL_REQUEST")
    headers = {}
    for line in lines[1:]:
        key, sep, value = line.partition(b":")
        key = key.lower()
        if not sep or key in headers or key not in EXPECTED_HEADERS:
            raise Stop("FINAL_HEADERS")
        headers[key] = value.strip(b" \t")
    length = headers.pop(b"content-length", b"")
    if (headers != {k: v for k, v in EXPECTED_HEADERS.items() if k != b"content-length"}
            or not re.fullmatch(rb"[1-9][0-9]{0,2}", length)):
        raise Stop("FINAL_HEADERS")
    size = int(length)
    if size > FINAL_MAX_BODY:
        raise Stop("FINAL_SIZE")
    while len(body) < size:
        conn.settimeout(remaining(deadline))
        chunk = conn.recv(size + 1 - len(body))
        if not chunk:
            raise Stop("FINAL_BODY")
        body += chunk
    if len(body) != size:
        raise Stop("FINAL_BODY")
    try:
        return json.loads(body.decode("ascii"), object_pairs_hook=unique_object)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Stop("FINAL_JSON") from None


def final_payload(event, published_ids):
    if (not isinstance(event, dict) or set(event) != FINAL_FIELDS
            or any(type(event[k]) is not str for k in FINAL_STRINGS)
            or event["host"] not in FINAL_HOSTS or event["method"] != "GET"
            or type(event["status"]) is not int or event["status"] != 200
            or any(event[k] is not True for k in ("html", "completed", "eligible"))):
        raise Stop("FINAL_INELIGIBLE")
    path, page_id = event["path"], event["page_id"]
    if path == "/detail.html":
        if not ID_RE.fullmatch(page_id) or page_id not in published_ids:
            raise Stop("UNPUBLISHED")
        target = "/ausmalbild/" + page_id
    elif path in FINAL_ROUTES and not page_id:
        target = FINAL_ROUTES[path]
    else:
        raise Stop("FINAL_PATH")
    hit = {"path": "/origin-request" + target}
    if event["source"]:
        if event["source"] not in FINAL_SOURCES:
            raise Stop("FINAL_SOURCE")
        hit["ref"] = FINAL_SOURCES[event["source"]]
    if event["country"]:
        if event["country"] not in FINAL_COUNTRIES:
            raise Stop("FINAL_COUNTRY")
        hit["location"] = event["country"]
    return json.dumps({"no_sessions": True, "hits": [hit]},
                      separators=(",", ":")).encode("ascii")


class FinalResponseCollector(Collector):
    """Reuse the bounded Unix peer and worker contract, never the consent site.

    This is an isolated source seam, not an activation flag or runtime entrypoint.
    Only the future reviewed operator can supply verified release prerequisites.
    """
    def __init__(self, listener, peer, catalog, sender, *, legal_release=False,
                 aggregate_site_verified=False):
        super().__init__(listener, peer, catalog, sender)
        self.enabled = legal_release is True and aggregate_site_verified is True

    def process(self, conn):
        if not self.enabled:
            raise Stop("FINAL_DISABLED")
        event = read_final_message(conn)
        self.sender(final_payload(event, self.catalog.get()))


def send_final_once(body, separate_site_credential):
    """Use only after validation/gating by FinalResponseCollector.

    Future private setup must verify the separate site's identity and Collect=18
    and bind its distinct count-only credential. Never load the V1 credential here.
    """
    _send_body_once(body, separate_site_credential, FINAL_BACKEND_HOST)


# Source-only adapter for the Nginx post-response syslog datagram. The timestamp
# is transport framing only and never forwarded. No hostname or raw log fields.
FINAL_DATAGRAM_MAX = 512
FINAL_DATAGRAM_PREFIX = re.compile(
    rb"<182>(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) "
    rb"[ 0-3][0-9] [0-2][0-9]:[0-5][0-9]:[0-5][0-9] aw_origin: ")


def datagram_payload(data, published_ids):
    match = FINAL_DATAGRAM_PREFIX.match(data)
    if len(data) > FINAL_DATAGRAM_MAX or not match:
        raise Stop("DATAGRAM_FRAME")
    try:
        event = json.loads(data[match.end():].decode("ascii"), object_pairs_hook=unique_object)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise Stop("DATAGRAM_JSON") from None
    return final_payload(event, published_ids)


class FinalDatagramCollector:
    """Existing collector alternative, not selected by the installed CLI/units.

    One packet/attempt at a time; kernel queue only, no reply, spool or retry.
    Caller must supply a verified private socket and independent site credential.
    """
    def __init__(self, listener, peer, catalog, sender, *, legal_release=False,
                 aggregate_site_verified=False):
        if (listener.family != socket.AF_UNIX or listener.type != socket.SOCK_DGRAM
                or not isinstance(peer, tuple) or len(peer) != 2
                or any(type(x) is not int or not 1 <= x < 2**32 - 1 for x in peer)):
            raise Stop("DATAGRAM_SOCKET_OR_PEER")
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
        self.listener, self.peer, self.catalog, self.sender = listener, peer, catalog, sender
        self.enabled = legal_release is True and aggregate_site_verified is True
        self.stop = threading.Event()

    def receive_once(self):
        size = struct.calcsize("iII")
        data, control, flags, _ = self.listener.recvmsg(
            FINAL_DATAGRAM_MAX, socket.CMSG_SPACE(size), socket.MSG_CMSG_CLOEXEC)
        credentials = []
        invalid = bool(flags & (socket.MSG_TRUNC | socket.MSG_CTRUNC))
        for level, kind, value in control:
            if level == socket.SOL_SOCKET and kind == socket.SCM_CREDENTIALS and len(value) == size:
                credentials.append(struct.unpack("iII", value))
            else:
                invalid = True
                # Reject unexpected descriptor passing without leaking descriptors.
                if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
                    width = struct.calcsize("i")
                    for fd in struct.iter_unpack("i", value[:len(value) // width * width]):
                        os.close(fd[0])
        if (invalid or len(credentials) != 1 or credentials[0][0] <= 0
                or credentials[0][1:] != self.peer or not self.enabled):
            return "DROPPED"
        try:
            body = datagram_payload(data, self.catalog.get())
        except Exception:
            return "DROPPED"
        try:
            self.sender(body)
        except Exception:
            return "DELIVERY_UNKNOWN"
        return "ACCEPTED"

    def serve(self):
        self.listener.settimeout(0.1)
        while not self.stop.is_set():
            try:
                self.receive_once()
            except socket.timeout:
                continue
        # Socket lifecycle remains with the separately approved operator.


def activated_socket():
    if (os.environ.get("LISTEN_PID") != str(os.getpid())
            or os.environ.get("LISTEN_FDS") != "1"
            or os.environ.get("LISTEN_FDNAMES") != "origin"):
        raise Stop("ACTIVATION_FDS")
    conn = socket.socket(fileno=3)
    os.set_inheritable(3, False)
    if (conn.family != socket.AF_UNIX or conn.type != socket.SOCK_STREAM
            or conn.getsockname() != SOCKET_PATH
            or conn.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1):
        raise Stop("ACTIVATION_SOCKET")
    info = os.lstat(SOCKET_PATH)
    if (not stat.S_ISSOCK(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o660
            or info.st_uid != os.geteuid() or info.st_gid != os.getegid()):
        raise Stop("SOCKET_OWNER_MODE")
    parent = os.lstat(Path(SOCKET_PATH).parent)
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != 0 or parent.st_mode & 0o022:
        raise Stop("SOCKET_DIRECTORY")
    return conn


def expected_contract():
    return {"schema": "ausmalwiese.origin-collector.v1", "issue": 1274,
            "socket": SOCKET_PATH, "socket_mode": "0660", "fd_name": "origin",
            "route": "/internal/origin-count", "method": "POST", "body_bytes": 21,
            "prefix": "/origin-detail-request/", "max_active": MAX_ACTIVE,
            "max_header": MAX_HEADER, "request_seconds": REQUEST_SECONDS,
            "backend_seconds": BACKEND_SECONDS, "retries": 0,
            "request_logs": False, "public_listener": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check-contract", action="store_true")
    modes.add_argument("--serve", action="store_true")
    parser.add_argument("--contract", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if json.loads(args.contract.read_text()) != expected_contract():
            raise Stop("CONTRACT_DRIFT")
        if args.check_contract:
            print("GOATCOUNTER_ORIGIN=SOURCE_OK_NOT_LIVE")
            return 0
        if (platform.system() != "Linux" or platform.node() != "rpi5"
                or platform.machine() not in ("aarch64", "arm64")
                or os.geteuid() == 0 or pwd.getpwuid(os.geteuid()).pw_name != SERVICE_USER):
            raise Stop("RUNTIME_IDENTITY")
        peer = parse_peer(read_regular(PEER_PATH, 256, root_owned=True))
        root = os.environ.get("CREDENTIALS_DIRECTORY", "")
        if not os.path.isabs(root):
            raise Stop("CREDENTIAL_DIRECTORY")
        token = validate_token(read_regular(Path(root) / "goatcounter-token", 512))
        catalog = Catalog()
        catalog.get()
        listener = activated_socket()
        collector = Collector(listener, peer, catalog, lambda page: send_once(page, token))
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: collector.stop.set())
        notify = os.environ.get("NOTIFY_SOCKET", "")
        if not notify.startswith(("/", "@")):
            raise Stop("NOTIFY_SOCKET")
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
            channel.settimeout(0.2)
            channel.sendto(b"READY=1", "\0" + notify[1:] if notify.startswith("@") else notify)
        try:
            collector.serve()
        finally:
            listener.close()
        return 0
    except Exception:
        # No exception text: config/request/token values never become log output.
        print("GOATCOUNTER_ORIGIN=STOP")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
