from datetime import datetime, timedelta
import unittest

from automation import AutomationController, AutomationSettings
from ups_core import (
    BATTERY_PACK_AH,
    USER_CONFIRMED_SOC_CALIBRATION,
    build_command_payload,
    estimate_battery_percent,
    estimate_runtime_minutes,
    parse_q1,
)


SAMPLE = b"(238.2 238.2 236.7 029 50.0 29.9 --.- 00001000\r"


class ParseQ1Tests(unittest.TestCase):
    def test_valid_packet_maps_avr_bit_correctly(self):
        data = parse_q1(SAMPLE)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data.vin, 238.2)
        self.assertEqual(data.vout, 236.7)
        self.assertEqual(data.load_pct, 29)
        self.assertEqual(data.battery_v, 29.9)
        self.assertIsNone(data.temperature_c)
        self.assertFalse(data.avr_active)  # AVR is bits[2], not bits[4].
        self.assertTrue(data.line_interactive)
        self.assertTrue(data.on_ac)

    def test_stale_prefix_is_ignored_and_flags_follow_documented_order(self):
        packet = b"old tail (230.0 220.0 229.0 010 50.0 25.0 --.- 11110101\r"
        data = parse_q1(packet)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertFalse(data.on_ac)
        self.assertTrue(data.battery_low)
        self.assertTrue(data.avr_active)
        self.assertFalse(data.line_interactive)
        self.assertTrue(data.test_active)
        self.assertTrue(data.beeper_on)

    def test_bad_or_incomplete_packet_is_rejected(self):
        self.assertIsNone(parse_q1(b"(238.2 238.2"))
        self.assertIsNone(parse_q1(b"garbage"))
        self.assertIsNone(parse_q1(b"(x 238.2 236.7 029 50.0 29.9 --.- 00001000\r"))
        self.assertIsNone(parse_q1(b"(238.2 238.2 236.7 129 50.0 29.9 --.- 00001000\r"))
        self.assertIsNone(parse_q1(b"(238.2 238.2 236.7 029 50.0 29.9 --.- 0000100x\r"))


class CommandTests(unittest.TestCase):
    def test_commands_are_fixed_eight_byte_reports(self):
        self.assertEqual(build_command_payload("Q"), b"\x00Q\r\x00\x00\x00\x00\x00")
        self.assertEqual(build_command_payload("TL"), b"\x00TL\r\x00\x00\x00\x00")
        self.assertEqual(build_command_payload("S01"), b"\x00S01\r\x00\x00\x00")

    def test_unknown_or_oversized_commands_are_rejected(self):
        for command in ("Q1", "S01R0002", "TEST", "S1000"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                build_command_payload(command)


class EstimateTests(unittest.TestCase):
    def test_sodium_pack_capacity_is_3_2_ah_in_series(self):
        self.assertEqual(BATTERY_PACK_AH, 3.2)
        self.assertEqual(USER_CONFIRMED_SOC_CALIBRATION, ((20.0, 0), (29.9, 100)))

    def test_estimates_need_user_calibration(self):
        self.assertIsNone(estimate_battery_percent(24.0, None))
        self.assertIsNone(estimate_battery_percent(24.0, [(21.0, 0)]))
        self.assertIsNone(estimate_runtime_minutes(50, None))
        points = [(21.0, 0), (23.0, 25), (26.0, 75), (29.0, 100)]
        self.assertEqual(estimate_battery_percent(24.5, points), 50)
        self.assertEqual(estimate_battery_percent(20.0, points), 0)
        self.assertIsNone(estimate_battery_percent(24.0, [(21.0, 50), (25.0, 40)]))
        self.assertEqual(estimate_runtime_minutes(50, [(20, 45), (80, 15)]), 30)
        self.assertIsNone(estimate_runtime_minutes(10, [(20, 45), (80, 15)]))
        self.assertIsNone(estimate_runtime_minutes(50, [(20, 15), (80, 45)]))


class AutomationTests(unittest.TestCase):
    def telemetry(self, on_ac: bool, battery_v: float = 22.0, beeper: bool = True):
        bits = ("0" if on_ac else "1") + "0" + "0" + "0" + "1" + "0" + "0" + ("1" if beeper else "0")
        packet = f"(230.0 230.0 230.0 020 50.0 {battery_v:.1f} --.- {bits}\r".encode()
        parsed = parse_q1(packet)
        assert parsed is not None
        return parsed

    def test_automations_are_off_by_default(self):
        controller = AutomationController()
        self.assertFalse(controller.settings.night_mute_enabled)
        self.assertFalse(controller.settings.shutdown_enabled)
        self.assertEqual(controller.settings.shutdown_voltage_v, 20.0)
        now = datetime(2026, 1, 1, 23, 30)
        controller.observe(self.telemetry(True), now)
        actions = controller.observe(self.telemetry(False, 20.0), now + timedelta(seconds=60))
        self.assertEqual(actions, [])

    def test_shutdown_requires_persistent_low_voltage_and_cancels_on_ac_restore(self):
        settings = AutomationSettings(shutdown_enabled=True, shutdown_voltage_v=22.4, shutdown_hold_seconds=20)
        controller = AutomationController(settings)
        now = datetime(2026, 1, 1, 12)
        self.assertEqual(controller.observe(self.telemetry(False, 22.0), now), [])
        self.assertEqual(controller.observe(self.telemetry(False, 22.0), now + timedelta(seconds=9)), [])
        self.assertEqual(controller.observe(self.telemetry(False, 22.0), now + timedelta(seconds=18)), [])
        actions = controller.observe(self.telemetry(False, 22.0), now + timedelta(seconds=21))
        self.assertEqual([action.kind for action in actions], ["schedule_shutdown"])
        actions = controller.observe(self.telemetry(True, 28.0), now + timedelta(seconds=24))
        self.assertEqual([action.kind for action in actions], ["cancel_shutdown"])

    def test_night_mute_only_on_transition_and_when_beeper_is_on(self):
        settings = AutomationSettings(night_mute_enabled=True, night_start="23:00", night_end="07:00")
        controller = AutomationController(settings)
        now = datetime(2026, 1, 1, 23, 30)
        controller.observe(self.telemetry(True), now)
        actions = controller.observe(self.telemetry(False, beeper=True), now + timedelta(seconds=3))
        self.assertEqual([action.kind for action in actions], ["mute_beeper"])
        self.assertEqual(controller.observe(self.telemetry(False, beeper=True), now + timedelta(seconds=6)), [])


if __name__ == "__main__":
    unittest.main()
