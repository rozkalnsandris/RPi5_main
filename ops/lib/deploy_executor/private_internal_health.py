"""Pure validation of projected container health evidence. No Docker or I/O.

Source-only: not a collector, registry mode, or deployment admission provider.
"""
from datetime import datetime, timedelta, timezone
import re

_KEYS = frozenset({
    'container_id', 'image_id', 'image_ref', 'source_sha', 'healthcheck_sha256',
    'running', 'paused', 'restarting', 'dead', 'status', 'failing_streak',
    'started_at', 'last_start', 'last_end', 'last_exit_code',
})
_HEX = r'[0-9a-f]{64}'
_REF = r'ghcr\.io/[a-z0-9][a-z0-9._-]{0,99}/[a-z0-9][a-z0-9._-]{0,99}@sha256:' + _HEX
_TIME = r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z'


def _matches(value, pattern):
    return type(value) is str and re.fullmatch(pattern, value) is not None


def _utc(value):
    if not _matches(value, _TIME):
        raise ValueError('invalid timestamp')
    return datetime.fromisoformat(value[:-1] + '+00:00')


def valid_internal_health(evidence, *, container_id, image_id, image_ref,
                          source_sha, healthcheck_sha256, now, max_age_seconds):
    """Check only a trusted, sanitized snapshot against independently fixed expectations.

    The collector must obtain the exact container identity and hash the actual
    healthcheck config; raw inspect/environment and health log output are excluded.
    A true result proves the internal check passed, not HTTP/auth readiness.
    """
    if (type(evidence) is not dict or set(evidence) != _KEYS
            or type(now) is not datetime or now.tzinfo is None
            or now.utcoffset() != timedelta(0)
            or type(max_age_seconds) is not int or not 1 <= max_age_seconds <= 300):
        return False
    for key, expected, pattern in (
        ('container_id', container_id, _HEX),
        ('image_id', image_id, 'sha256:' + _HEX),
        ('image_ref', image_ref, _REF),
        ('source_sha', source_sha, r'[0-9a-f]{40}'),
        ('healthcheck_sha256', healthcheck_sha256, _HEX),
    ):
        if not _matches(expected, pattern) or evidence[key] != expected:
            return False
    if (evidence['running'] is not True or evidence['paused'] is not False
            or evidence['restarting'] is not False or evidence['dead'] is not False
            or evidence['status'] != 'healthy'
            or type(evidence['failing_streak']) is not int or evidence['failing_streak'] != 0
            or type(evidence['last_exit_code']) is not int or evidence['last_exit_code'] != 0):
        return False
    try:
        started, first, last = map(_utc, (evidence['started_at'], evidence['last_start'],
                                         evidence['last_end']))
        return started <= first <= last <= now and now - last <= timedelta(seconds=max_age_seconds)
    except (ValueError, OverflowError):
        return False
