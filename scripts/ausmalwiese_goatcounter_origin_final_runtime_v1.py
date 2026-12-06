#!/usr/bin/env python3
"""Private final-datagram runtime candidate. No release receipt is shipped."""
import argparse
import grp
import json
import os
from pathlib import Path
import platform
import pwd
import re
import signal
import socket
import stat
import sys

# -I excludes the script directory; only the colocated, reviewed module is used.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ausmalwiese_goatcounter_origin_v1 as origin

SOCKET_PATH = "/run/ausmalwiese-pageview/origin-final.sock"
INSTALL_ROOT = origin.INSTALL_ROOT / "final-v1"
RELEASE_PATH = INSTALL_ROOT / "release.json"
CREDENTIAL = "origin-final-count-token"
GATES = frozenset({"legal_release", "verified_ingress", "aggregate_site_verified",
                   "prior_choice_transition_verified"})


def parse_release(raw):
    obj = json.loads(raw, object_pairs_hook=origin.unique_object)
    if (not isinstance(obj, dict) or set(obj) != GATES | {
            "schema", "site", "collect_nothing", "retention_days", "peer",
            "application_sha", "evidence_sha256"}
            or obj["schema"] != "ausmalwiese.origin-final-release.v1"
            or any(obj[k] is not True for k in GATES)
            or obj["site"] != origin.FINAL_BACKEND_HOST.decode("ascii")
            or type(obj["collect_nothing"]) is not int or obj["collect_nothing"] != 1
            or type(obj["retention_days"]) is not int or obj["retention_days"] != 365
            or not isinstance(obj["application_sha"], str)
            or not re.fullmatch(r"[0-9a-f]{40}", obj["application_sha"])
            or not isinstance(obj["evidence_sha256"], str)
            or not re.fullmatch(r"[0-9a-f]{64}", obj["evidence_sha256"])):
        raise origin.Stop("FINAL_RELEASE")
    return origin.parse_peer(json.dumps(obj["peer"]).encode("ascii"))


def trusted_directory(path):
    for directory in (path, *path.parents):
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise origin.Stop("FINAL_DIRECTORY")


def require_identity():
    if (platform.system() != "Linux" or platform.node() != "rpi5"
            or platform.machine() not in ("aarch64", "arm64")
            or os.geteuid() == 0 or pwd.getpwuid(os.geteuid()).pw_name != origin.SERVICE_USER
            or os.getegid() != grp.getgrnam(origin.SERVICE_USER).gr_gid):
        raise origin.Stop("FINAL_IDENTITY")


def activated_socket():
    if (os.environ.get("LISTEN_PID") != str(os.getpid())
            or os.environ.get("LISTEN_FDS") != "1"
            or os.environ.get("LISTEN_FDNAMES") != "origin-final"):
        raise origin.Stop("FINAL_FDS")
    conn = socket.socket(fileno=3)
    try:
        os.set_inheritable(3, False)
        if (conn.family != socket.AF_UNIX or conn.type != socket.SOCK_DGRAM
                or conn.getsockname() != SOCKET_PATH
                or conn.getsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED) != 1):
            raise origin.Stop("FINAL_SOCKET")
        trusted_directory(Path(SOCKET_PATH).parent)
        info = os.lstat(SOCKET_PATH)
        if (not stat.S_ISSOCK(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o660
                or info.st_uid != os.geteuid() or info.st_gid != os.getegid()):
            raise origin.Stop("FINAL_SOCKET_MODE")
        return conn
    except Exception:
        conn.close()
        raise


def notify_ready():
    notify = os.environ.get("NOTIFY_SOCKET", "")
    if not notify.startswith(("/", "@")):
        raise origin.Stop("FINAL_NOTIFY")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as channel:
        channel.settimeout(0.2)
        channel.sendto(b"READY=1", "\0" + notify[1:] if notify.startswith("@") else notify)


def serve():
    require_identity()
    trusted_directory(INSTALL_ROOT)
    # No credential read or event admission until the separate root receipt passes.
    peer = parse_release(origin.read_regular(RELEASE_PATH, 4096, root_owned=True))
    catalog = origin.Catalog()
    catalog.get()
    with activated_socket() as listener:
        root = os.environ.get("CREDENTIALS_DIRECTORY", "")
        if not os.path.isabs(root):
            raise origin.Stop("FINAL_CREDENTIAL_DIRECTORY")
        credential = origin.validate_token(origin.read_regular(Path(root) / CREDENTIAL, 512))
        collector = origin.FinalDatagramCollector(
            listener, peer, catalog, lambda body: origin.send_final_once(body, credential),
            legal_release=True, aggregate_site_verified=True)
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: collector.stop.set())
        notify_ready()
        collector.serve()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true", required=True)
    parser.parse_args(argv)
    try:
        serve()
        return 0
    except Exception:
        print("GOATCOUNTER_ORIGIN_FINAL=STOP")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
