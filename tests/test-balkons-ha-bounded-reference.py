#!/usr/bin/env python3
"""Offline reference structure and Jinja predicates; never call HA or MQTT."""
import math
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import yaml
from jinja2 import StrictUndefined
from jinja2.nativetypes import NativeEnvironment

SOURCE = Path(__file__).resolve().parents[1] / 'ops/homeassistant/balkons-watering-bounded-reference.yaml'
START = 'balkons_watering_bounded_reference'
STOP = 'balkons_watering_stop_reference'
ARM = 'input_boolean.balkons_watering_arm_reference'
WEATHER = 'weather.forecast_home'
PUMP = 'switch.balkona_laistisana_suknis'
TZ = ZoneInfo('Europe/Berlin')
GUARD = {'condition': 'template', 'value_template': '{{ false }}'}


def nodes(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from nodes(child)
    elif isinstance(value, list):
        for child in value:
            yield from nodes(child)


def is_number(value):
    try:
        return math.isfinite(float(value))
    except (ValueError, TypeError, OverflowError):
        return False


def as_datetime(value, default=None):
    try:
        return datetime.fromtimestamp(value, TZ) if isinstance(value, (float, int)) else datetime.fromisoformat(value)
    except (ValueError, TypeError, OverflowError):
        return default


class Reference(unittest.TestCase):
    def setUp(self):
        self.package = yaml.safe_load(SOURCE.read_text(encoding='utf-8'))
        self.seq = self.package['script'][START]['sequence']
        self.stop = self.package['script'][STOP]['sequence']
        self.clock = datetime(2026, 11, 28, 11, tzinfo=TZ)
        self.values = {ARM: 'on', WEATHER: 'sunny', PUMP: 'off'}
        self.attrs = {'temperature': 8, 'temperature_unit': '°C'}
        self.generation = SimpleNamespace(context=SimpleNamespace(id='a'), last_changed=self.clock)
        self.env = NativeEnvironment(undefined=StrictUndefined)
        self.env.globals.update(now=lambda: self.clock, as_timestamp=lambda d: d.timestamp(),
                                as_datetime=as_datetime, as_local=lambda d: d.astimezone(TZ),
                                timedelta=timedelta, is_number=is_number,
                                has_value=lambda k: self.values.get(k) not in (None, 'unknown', 'unavailable', ''),
                                state_attr=lambda k, a: self.attrs.get(a) if k == WEATHER else None,
                                is_state=lambda k, v: self.values.get(k) == v,
                                states={ARM: self.generation})
        self.env.filters['regex_match'] = lambda v, p: bool(re.match(p, v))
        self.vars = dict(arm=ARM, weather=WEATHER, pump=PUMP,
                         day=self.clock.date().isoformat(), started_at=self.clock.timestamp(),
                         arm_generation='arm:a:' + self.clock.isoformat(),
                         request_payload='water45:%010d' % self.clock.timestamp(),
                         forecast_response=self.forecast())

    def forecast(self):
        return {WEATHER: {'forecast': [dict(datetime=(self.clock + timedelta(days=i)).isoformat(), templow=5) for i in (0, 1)]}}

    def render(self, template, **values):
        rendered = self.env.from_string(template).render(**(self.vars | values))
        if isinstance(rendered, str) and rendered.strip() in ('True', 'False'):
            return rendered.strip() == 'True'
        return rendered

    def predicate(self, alias):
        return next(s['value_template'] for s in self.seq if s.get('alias') == alias)

    def test_inhibits_and_single_publish(self):
        self.assertEqual(set(self.package), {'input_boolean', 'script', 'automation'})
        self.assertEqual(set(self.package['input_boolean']), {'balkons_watering_arm_reference'})
        self.assertIs(self.package['input_boolean']['balkons_watering_arm_reference']['initial'], False)
        self.assertEqual(set(self.package['script']), {START, STOP})
        self.assertEqual(self.package['script'][START]['mode'], 'single')
        automation, = self.package['automation']
        self.assertIs(automation['initial_state'], False)
        self.assertEqual(automation['triggers'], [{'trigger': 'time', 'at': '11:00:00'}])
        self.assertEqual(automation['conditions'], [GUARD])
        self.assertEqual(automation['actions'], [{'action': 'script.' + START}])
        gates = [n for n in nodes(self.package) if {k: v for k, v in n.items() if k != 'alias'} == GUARD]
        self.assertEqual(len(gates), 5)
        for sequence in (self.seq, self.stop):
            self.assertEqual({k: v for k, v in sequence[0].items() if k != 'alias'}, GUARD)
            self.assertFalse(any(set(n) & {'repeat', 'wait_template', 'wait_for_trigger', 'parallel', 'choose'} for n in nodes(sequence)))
        actions = [n['action'] for n in nodes(self.seq) if 'action' in n]
        self.assertEqual(actions, ['weather.get_forecasts', 'mqtt.publish'])
        self.assertEqual(self.seq[-1], {'action': 'mqtt.publish', 'data': {'topic': 'balkons/sukna/komanda', 'payload': '{{ request_payload }}', 'qos': 0, 'retain': False}})
        self.assertEqual([s['action'] for s in self.stop[1:]], ['input_boolean.turn_off', 'script.turn_off', 'mqtt.publish'])
        self.assertTrue(all(s['continue_on_error'] is True for s in self.stop[1:3]))
        self.assertEqual(self.stop[-1]['data'], {'topic': 'balkons/sukna/komanda', 'payload': 'OFF', 'qos': 1, 'retain': False})
        self.assertNotRegex(SOURCE.read_text(), r'ticket45:|offer2:|start45:|ha45/reply|sensor\.balkona_laistisana_puke_|input_datetime\.')

    def test_weather_rejects_frost_invalid_or_incomplete(self):
        pred = self.predicate('Current temperature and daily lows must exceed 2 C')
        self.assertIs(self.render(pred), True)
        for bad in (None, 2, -3, True, float('nan'), float('inf'), 'unknown'):
            rows = self.forecast()
            rows[WEATHER]['forecast'][1]['templow'] = bad
            self.assertIs(self.render(pred, forecast_response=rows), False)
        for bad in (None, {}, {WEATHER: {'forecast': []}}, {WEATHER: {'forecast': self.forecast()[WEATHER]['forecast'][:1]}}):
            self.assertIs(self.render(pred, forecast_response=bad), False)
        duplicate = self.forecast()
        duplicate[WEATHER]['forecast'].append(duplicate[WEATHER]['forecast'][0])
        self.assertIs(self.render(pred, forecast_response=duplicate), False)
        for bad in (None, 2, False, float('nan')):
            self.attrs['temperature'] = bad
            self.assertIs(self.render(pred), False)
        self.attrs['temperature'] = 8
        self.attrs['temperature_unit'] = '°F'
        self.assertIs(self.render(pred), False)

    def test_fresh_request_and_cancellation(self):
        template = next(s['variables']['request_payload'] for s in self.seq if 'request_payload' in s.get('variables', {}))
        self.assertEqual(self.render(template), self.vars['request_payload'])
        pred = self.predicate('Final local admission check')
        self.assertIs(self.render(pred), True)
        for bad in ('ON', 'water45:0000000000', 'water45:123', self.vars['request_payload'] + '\n', 'water45:%010d' % (self.clock.timestamp() + 1), 'water45:%010d' % (self.clock.timestamp() - 2)):
            self.assertIs(self.render(pred, request_payload=bad), False)
        for key, bad in ((ARM, 'off'), (PUMP, 'on'), (PUMP, 'unknown'), (WEATHER, 'unavailable')):
            old = self.values[key]
            self.values[key] = bad
            self.assertIs(self.render(pred), False)
            self.values[key] = old
        self.generation.last_changed += timedelta(milliseconds=1)
        self.assertIs(self.render(pred), False)
        self.generation.last_changed -= timedelta(milliseconds=1)
        self.attrs['temperature'] = 2
        self.assertIs(self.render(pred), False)
        self.attrs['temperature'] = 8
        self.clock += timedelta(minutes=1)
        self.assertIs(self.render(pred), False)

    def test_timezone_and_dst(self):
        pred = self.predicate('Current temperature and daily lows must exceed 2 C')
        for month, day in ((3, 28), (10, 31)):
            self.clock = datetime(2027, month, day, 11, tzinfo=TZ)
            self.assertIs(self.render(pred, forecast_response=self.forecast()), True)
        self.clock = self.clock.astimezone(ZoneInfo('UTC'))
        self.assertIs(self.render(pred, forecast_response=self.forecast()), False)


if __name__ == '__main__':
    unittest.main()
