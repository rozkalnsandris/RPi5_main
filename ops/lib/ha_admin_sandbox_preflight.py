"""No-secret sandbox plan for the installed HA launcher; never dispatches a unit.

Run --self-test offline; --plan prints a fixed two-unit argv plan. The plan is
not authorization. The independently reviewed source is sent as the isolated
Python worker, not installed or executed as root.

Future LIVE gate (not granted here): bind this merged source/blob and the
installed SOURCE/MANIFEST/PLAN; independently rehash the installed release
and run its metadata-only check, require credential absent, no permit or
consumed marker, and all three unit names unused. Confirm trusted systemd
252/Python 3.11/aarch64/rpi5, no static probe identity, and no credential
injection through unit defaults/drop-ins. Do not inspect protected contents.
Capture real system manager net/mount namespace inode metadata (PID 1), and
confirm the executor is on the host. Verify AF_INET6 socket creation outside
these units without sending traffic; otherwise family-denial evidence is
inconclusive. Compare the plan properties to the independently verified
installed launcher: only unit name, worker, removed credential, added
PrivateNetwork and (control only) removed IP filter may differ.

Authorize the exact two fixed transient units, control then filtered, once.
Use trusted argv directly (no shell), DEVNULL stdin, bounded 65s wait per
unit, fixed environment, and strict projected output; no other services,
credentials, permit, file installation or HA calls. Check effective unit
properties and terminal lifecycle (including no restart and configured
start/run/stop bounds) using allowlisted metadata; a configured timeout is
not a measured timeout. Require control success before filtered dispatch.
On any failure/timeout/ambiguity stop, preserve evidence, do not stop,
retry, clean up or run an alternate unit; intrinsic --collect is expected.
No test unit is the real probe unit. No test creates persistent files.

Require both synthetic results plus independent lifecycle/metadata evidence.
The private network tests demonstrate filtering on local synthetic UDP,
not the production namespace, credential delivery, or HA authentication.
Separately verify HA origin/listener identity read-only before token setup.
Do not treat this plan or offline tests as sandbox PASS or token authority.
Systemd 252 references: Debian bookworm systemd.exec(5),
systemd.resource-control(5), systemd-run(1).
"""
import errno
import json
import os
import pwd
import resource
import socket
import sys
import time

SOURCE = '6c4206e0f2aa050c288d59ea2259f8580ad4e406'
MANIFEST = '1455cca05a3286690272bdbb4c66293d05f2db311a4f8c2a66781bbe9354fa54'
PLAN = '313e66a00981017bd4ba67a37a019b5a7b955a47e2ff7d3cba993150e6a84ce3'
USER = 'rpi5-ha-admin-probe'
ROOT = '/usr/local/libexec/rpi5-ha-admin'
PROPERTIES = (
    'DynamicUser=yes', 'User=' + USER, 'ProtectSystem=strict',
    'ProtectHome=yes', 'PrivateTmp=yes', 'PrivateDevices=yes',
    'NoNewPrivileges=yes', 'CapabilityBoundingSet=', 'AmbientCapabilities=',
    'LimitCORE=0', 'ProtectKernelTunables=yes', 'ProtectKernelModules=yes',
    'ProtectControlGroups=yes', 'RestrictSUIDSGID=yes',
    'RestrictAddressFamilies=AF_INET AF_UNIX', 'UMask=0077',
    'TimeoutStartSec=10s', 'RuntimeMaxSec=45s', 'TimeoutStopSec=3s',
    'Restart=no', 'KillMode=control-group', 'WorkingDirectory=/',
    'UnsetEnvironment=LD_PRELOAD LD_LIBRARY_PATH PYTHONPATH PYTHONHOME HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy',
)
FILTER = ('IPAddressDeny=any', 'IPAddressAllow=127.0.0.1/32')
MODES = ('control', 'filtered')


def require(ok):
    if not ok:
        raise ValueError('sandbox check failed')


def unit(mode):
    require(mode in MODES)
    return 'rpi5-ha-admin-sandbox-' + mode + '.service'


def argv(mode, netns, mntns, worker_source):
    require(mode in MODES and type(netns) is int and netns > 0)
    require(type(mntns) is int and mntns > 0)
    require(isinstance(worker_source, str) and 0 < len(worker_source) < 32768)
    props = PROPERTIES + ('PrivateNetwork=yes',) + (FILTER if mode == 'filtered' else ())
    return ['/usr/bin/systemd-run', '--unit=' + unit(mode), '--wait', '--pipe',
            '--quiet', '--collect', '--service-type=exec',
            *('--property=' + p for p in props), '--', '/usr/bin/python3.11',
            '-ISB', '-c', worker_source, '--worker', mode, str(netns), str(mntns)]


def inaccessible(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        return exc.errno in (errno.EACCES, errno.EPERM)
    os.close(fd)
    return False


def udp_echo(address):
    """Only called after private namespace proof. No DNS, HA or external target."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as receiver:
        receiver.bind((address, 0))
        receiver.settimeout(1.0)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            sender.bind((address, 0))
            marker = b'ha-sandbox-synthetic'
            try:
                sender.sendto(marker, receiver.getsockname())
                raw, peer = receiver.recvfrom(128)
            except TimeoutError:
                return False
            except OSError as exc:
                if exc.errno in (errno.EACCES, errno.EPERM):
                    return False
                raise
            require(raw == marker and peer == sender.getsockname())
            return True


def worker(mode, host_netns, host_mntns):
    require(mode in MODES and os.geteuid() != 0 and os.getegid() != 0)
    require(host_netns > 0 and host_mntns > 0)
    require(pwd.getpwuid(os.geteuid()).pw_name == USER)
    require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode)
    # Prove isolation before creating even a synthetic socket.
    require(os.stat('/proc/self/ns/net').st_ino != host_netns)
    require(os.stat('/proc/self/ns/mnt').st_ino != host_mntns)
    with open('/proc/net/dev', encoding='ascii') as f:
        interfaces = {line.split(':', 1)[0].strip() for line in f if ':' in line}
    require(interfaces == {'lo'})
    with open('/proc/self/status', encoding='ascii') as f:
        status = dict(line.rstrip().split(':', 1) for line in f if ':' in line)
    require(all(int(status[k].strip(), 16) == 0 for k in ('CapInh','CapPrm','CapEff','CapBnd','CapAmb')))
    require(status['NoNewPrivs'].strip() == '1' and status['Seccomp'].strip() == '2')
    require(resource.getrlimit(resource.RLIMIT_CORE) == (0, 0))
    require(os.statvfs(ROOT).f_flag & os.ST_RDONLY)
    require(inaccessible('/home') and inaccessible('/root'))
    left, right = socket.socketpair(socket.AF_UNIX)
    with left, right:
        left.settimeout(1.0)
        right.settimeout(1.0)
        left.sendall(b'x')
        require(right.recv(1) == b'x')
    try:
        sock = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    except OSError as exc:
        require(exc.errno == errno.EAFNOSUPPORT)
    else:
        sock.close()
        require(False)
    require(udp_echo('127.0.0.1'))
    other = udp_echo('127.0.0.2')
    require(other == (mode == 'control'))
    # Give the independent supervisor a bounded live metadata readback window.
    time.sleep(5)
    return {'status': 'SYNTHETIC_PASS', 'mode': mode, 'loopback_allowed': True,
            'other_loopback_allowed': other, 'isolated': True}


def self_test():
    from unittest.mock import patch
    from types import SimpleNamespace
    for mode in MODES:
        args = argv(mode, 1, 2, 'synthetic')
        require('--unit=' + unit(mode) in args and '--property=PrivateNetwork=yes' in args)
        require(not any('Credential' in p for p in args))
        require(all(('--property=' + p in args) == (mode == 'filtered') for p in FILTER))
        require(args[-7:] == ['-ISB','-c','synthetic','--worker',mode,'1','2'])
    for mode in ('probe', '', 'other'):
        try:
            argv(mode, 1, 2, 'synthetic')
        except ValueError:
            pass
        else:
            require(False)
    # A same-namespace worker must refuse before any socket is opened.
    with patch.object(os, 'geteuid', return_value=12345), patch.object(os, 'getegid', return_value=12345), patch.object(pwd, 'getpwuid', return_value=SimpleNamespace(pw_name=USER)), patch.object(sys, 'flags', SimpleNamespace(isolated=1,no_site=1,dont_write_bytecode=1)), patch.object(os, 'stat', return_value=SimpleNamespace(st_ino=1)), patch.object(socket, 'socket') as sock:
        try:
            worker('filtered', 1, 2)
        except ValueError:
            pass
        else:
            require(False)
        sock.assert_not_called()
    print('OFFLINE_SELF_TEST_PASS')


def main(args):
    try:
        if args == ['--self-test']:
            self_test()
        elif len(args) == 3 and args[0] == '--plan':
            with open(__file__, encoding='utf-8') as f:
                source = f.read(32769)
            print(json.dumps({'source': SOURCE, 'manifest_sha256': MANIFEST,
                'probe_plan_sha256': PLAN, 'commands': [argv(m, int(args[1]), int(args[2]), source) for m in MODES]}, sort_keys=True))
        elif len(args) == 4 and args[0] == '--worker':
            print(json.dumps(worker(args[1], int(args[2]), int(args[3])), sort_keys=True))
        else:
            require(False)
        return 0
    except (Exception, KeyboardInterrupt):
        print(json.dumps({'status':'BLOCKED_OR_STOP_NO_RETRY'}))
        return 1


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
