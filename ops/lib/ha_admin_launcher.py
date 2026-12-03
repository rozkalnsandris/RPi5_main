#!/usr/bin/python3.11 -ISB
"""Owner-armed, one-shot HA probe; never a general sudo/API gateway."""
import grp
import hashlib
import importlib.util
import json
import logging
import os
import pwd
import re
import resource
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path('/usr/local/libexec/rpi5-ha-admin')
STATE = Path('/var/lib/rpi5-ha-admin')
CREDENTIAL = Path('/etc/credstore.encrypted/ha-admin-api')
UNIT = 'rpi5-ha-admin-probe.service'
USER = 'rpi5-ha-admin-probe'
PYTHON = '/usr/bin/python3.11'
SYSTEMD = '/usr/lib/systemd/systemd'
SYSTEMD_RUN = '/usr/bin/systemd-run'
LAUNCHER = 'ops/lib/ha_admin_launcher.py'
CLIENT = 'ops/lib/ha_admin_api.py'
YAML = 'ops/homeassistant/balkons-watering-dry-run.yaml'
WHEELS = {
    'wheels/websockets-16.0-py3-none-any.whl': '1637db62fad1dc833276dded54215f2c7fa46912301a24bd94d45d46a011ceec',
    'wheels/pyyaml-6.0.3-cp311-cp311-manylinux2014_aarch64.manylinux_2_17_aarch64.manylinux_2_28_aarch64.whl': '10892704fc220243f5305762e276552a0395f7beb4dbf9b14ec8fd43b57f126c',
}
FILES = {LAUNCHER, CLIENT, YAML, *WHEELS}
ENV = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C'}


class Refused(Exception):
    pass


def require(ok):
    if not ok:
        raise Refused()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked(path, directory=False, private=False, uid=0):
    """lstat every ancestor; never follow links or read credential contents."""
    require(path.is_absolute() and '..' not in path.parts)
    for parent in reversed(path.parents):
        st = parent.lstat()
        require(stat.S_ISDIR(st.st_mode) and st.st_uid == uid and not st.st_mode & 0o022)
    st = path.lstat()
    require((stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode))
    require(st.st_uid == uid and not st.st_mode & 0o022)
    require(directory or st.st_nlink == 1)
    require(not private or not st.st_mode & 0o077)
    return st


def read_public(path, limit=2 * 1024 * 1024):
    checked(path)
    with path.open('rb') as f:
        raw = f.read(limit + 1)
    require(0 < len(raw) <= limit)
    return raw


def parse(raw):
    def pairs(items):
        value = dict(items)
        require(len(value) == len(items))
        return value
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=lambda _: require(False))


def probe_plan(source):
    require(isinstance(source, str) and re.fullmatch(r'[0-9a-f]{40}', source))
    return sha(canonical({'source': source, 'name': 'probe', 'operation': {
        'request': {'method': 'GET', 'endpoint': '/api/', 'body': 'null'},
        'projection': 'health', 'risk': 'READ', 'version': '', 'before': [], 'after': [],
    }}).encode())


def manifest():
    raw = read_public(ROOT / 'release.json', 8192)
    data = parse(raw)
    require(isinstance(data, dict) and set(data) == {'source', 'files'})
    source = data['source']
    digest = probe_plan(source)
    require(isinstance(data['files'], dict) and set(data['files']) == FILES)
    for name in sorted(FILES):
        expected = data['files'][name]
        require(isinstance(expected, str) and re.fullmatch(r'[0-9a-f]{64}', expected))
        require(name not in WHEELS or expected == WHEELS[name])
        require(sha(read_public(ROOT / name)) == expected)
    return {'source': source, 'manifest_sha256': sha(raw), 'plan_sha256': digest}


def permit_matches(permit, release, now):
    require(isinstance(permit, dict) and set(permit) == {*release, 'operation', 'target', 'expires_unix', 'sandbox_preflight_pass'})
    require(all(permit[key] == value for key, value in release.items()))
    require(permit['operation'] == 'probe' and permit['target'] == '127.0.0.1:8123')
    require(type(permit['expires_unix']) is int and now < permit['expires_unix'] <= now + 900)
    require(permit['sandbox_preflight_pass'] is True)


def consume(path):
    # Durable exclusive marker; a failed write or dispatch never permits replay.
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_WRONLY, 0o600)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    fd = os.open(path.parent, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def command(release):
    properties = (
        'DynamicUser=yes', 'User=' + USER, 'LoadCredentialEncrypted=ha-admin-api:' + str(CREDENTIAL),
        'ProtectSystem=strict', 'ProtectHome=yes', 'PrivateTmp=yes', 'PrivateDevices=yes',
        'NoNewPrivileges=yes', 'CapabilityBoundingSet=', 'AmbientCapabilities=', 'LimitCORE=0',
        'ProtectKernelTunables=yes', 'ProtectKernelModules=yes', 'ProtectControlGroups=yes',
        'RestrictSUIDSGID=yes', 'RestrictAddressFamilies=AF_INET AF_UNIX',
        'IPAddressDeny=any', 'IPAddressAllow=127.0.0.1/32', 'UMask=0077',
        'TimeoutStartSec=10s', 'RuntimeMaxSec=45s', 'TimeoutStopSec=3s', 'Restart=no',
        'KillMode=control-group', 'WorkingDirectory=/',
        'UnsetEnvironment=LD_PRELOAD LD_LIBRARY_PATH PYTHONPATH PYTHONHOME HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy',
    )
    return [SYSTEMD_RUN, '--unit=' + UNIT, '--wait', '--pipe', '--quiet', '--collect', '--service-type=exec',
            *('--property=' + p for p in properties), '--', PYTHON, '-ISB', str(ROOT / LAUNCHER), '--worker',
            release['source'], release['manifest_sha256'], release['plan_sha256']]


def result(raw):
    require(isinstance(raw, bytes) and len(raw) <= 1024)
    data = parse(raw)
    require(isinstance(data, dict) and set(data) == {'version', 'result'} and data['result'] is True)
    require(isinstance(data['version'], str) and re.fullmatch(r'20[0-9]{2}\.[0-9]{1,2}\.[0-9]{1,3}', data['version']))
    return data


def require_systemd_252():
    # Debian merged-/usr: use the fixed real binary, never follow the bin alias.
    checked(Path(SYSTEMD))
    version = subprocess.run([SYSTEMD, '--version'], env=ENV, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=4, check=True).stdout
    require(version.splitlines()[0].split()[:2] == [b'systemd', b'252'])


def host_preflight(need_credential=True):
    require(os.geteuid() == 0 and sys.version_info[:2] == (3, 11) and os.uname().machine == 'aarch64' and os.uname().nodename.split('.')[0] == 'rpi5')
    require(Path(__file__).absolute() == ROOT / LAUNCHER and sys.flags.isolated and sys.flags.no_site)
    checked(Path(PYTHON)); checked(Path(SYSTEMD_RUN))
    checked(STATE, directory=True, private=True)
    checked(CREDENTIAL.parent, directory=True)
    if need_credential:
        require(0 < checked(CREDENTIAL, private=True).st_size <= 16384)  # Metadata only.
    require(Path('/sys/fs/cgroup/cgroup.controllers').is_file())
    for lookup in (pwd.getpwnam, grp.getgrnam):
        try:
            lookup(USER)
        except KeyError:
            pass
        else:
            raise Refused()
    require_systemd_252()
    return manifest()


def pipe_secret(raw):
    require(isinstance(raw, bytes) and re.fullmatch(rb'[A-Za-z0-9._~-]{1,4095}\n?', raw))
    r, w = os.pipe()
    try:
        require(len(raw) <= os.fpathconf(w, 'PC_PIPE_BUF'))
        require(os.write(w, raw) == len(raw))
    except Exception:
        os.close(r)
        raise
    finally:
        os.close(w)
    return r


def worker(args):
    require(len(args) == 3 and os.geteuid() != 0 and sys.flags.isolated and sys.flags.no_site)
    require(pwd.getpwuid(os.geteuid()).pw_name == USER)
    require(Path(__file__).absolute() == ROOT / LAUNCHER)
    release = manifest()
    require(args == [release['source'], release['manifest_sha256'], release['plan_sha256']])
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    logging.disable(logging.CRITICAL)
    sys.path[:0] = [str(ROOT / name) for name in WHEELS]
    import yaml
    import websockets
    for dep, version, prefix in ((yaml, '6.0.3', 'wheels/pyyaml-'), (websockets, '16.0', 'wheels/websockets-')):
        require(dep.__version__ == version and str(dep.__file__).startswith(str(ROOT / prefix)))
    spec = importlib.util.spec_from_file_location('ha_admin_api', ROOT / CLIENT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    operation = module.registry()['probe']
    require(operation.risk == 'READ' and module.plan('probe', operation, release['source']) == release['plan_sha256'])
    directory = Path('/run/credentials') / UNIT
    require(os.environ.get('CREDENTIALS_DIRECTORY') == str(directory))
    # This read is inside the isolated service only, never the RDC/root launcher.
    fd = os.open(directory / 'ha-admin-api', os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, 'rb') as f:
        require(stat.S_ISREG(os.fstat(f.fileno()).st_mode))
        raw = f.read(4097)
    pipe = pipe_secret(raw)
    del raw
    if pipe != 3:
        os.dup2(pipe, 3, inheritable=False)
        os.close(pipe)
    def deadline(*_):
        raise TimeoutError()
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(40)
    try:
        token = module.inherited_token()
        with module.open_ws() as ws:
            reply = module.execute(module.Transport(token, ws), 'probe', operation, release['source'], release['plan_sha256'])
        return result(canonical(reply).encode())
    finally:
        signal.alarm(0)


def main(argv):
    consumed = False
    try:
        if argv[:1] == ['--worker']:
            answer = worker(argv[1:])
        else:
            require(argv in (['check'], ['probe']))
            release = host_preflight(need_credential=argv == ['probe'])
            if argv == ['check']:
                try:
                    require(0 < checked(CREDENTIAL, private=True).st_size <= 16384)
                    present = True
                except FileNotFoundError:
                    present = False
                answer = {'status': 'METADATA_PASS_NOT_AUTHENTICATED', 'credential_present': present, **release}
            else:
                path = STATE / 'probe.json'
                checked(path, private=True)
                permit_matches(parse(read_public(path, 8192)), release, int(time.time()))
                # Conservative: from this point any ambiguity is a consumed attempt.
                consumed = True
                consume(STATE / 'probe.consumed')
                p = subprocess.run(command(release), env=ENV, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=65, check=True)
                answer = result(p.stdout)
        print(canonical(answer))
        return 0
    except (Exception, KeyboardInterrupt):
        print(canonical({'status': 'STOP_UNKNOWN_NO_RETRY' if consumed else 'BLOCKED'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
