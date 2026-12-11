import unittest
from datetime import UTC, date, datetime

from cnb_assistant.digest_calendar import clock_value, in_quiet, latest_slot, local_slot, next_slots
from cnb_assistant.domain import CnbError


class DigestCalendar(unittest.TestCase):
    def values(self, **changes):
        return {
            "timezone": "Asia/Ho_Chi_Minh",
            "cadence": "daily",
            "weekday": 0,
            "local_time": "08:00",
            "quiet_enabled": True,
            "quiet_start": "22:00",
            "quiet_end": "07:00",
            **changes,
        }

    def test_daily_uses_local_date_and_strict_next_after_slot(self):
        values = self.values()
        at = datetime(2026, 12, 11, 0, 59, tzinfo=UTC)
        slots = next_slots(values, at)
        self.assertEqual(slots[0], datetime(2026, 12, 11, 1, tzinfo=UTC))
        self.assertEqual(next_slots(values, slots[0], 1)[0], datetime(2026, 12, 12, 1, tzinfo=UTC))
        self.assertEqual(latest_slot(values, slots[0]), slots[0])

    def test_weekly_uses_weekday_and_has_no_daily_drift(self):
        values = self.values(cadence="weekly", weekday=4, local_time="17:30")
        slots = next_slots(values, datetime(2026, 12, 11, 10, 31, tzinfo=UTC))
        self.assertEqual(
            slots,
            [
                datetime(2026, 12, 18, 10, 30, tzinfo=UTC),
                datetime(2026, 12, 25, 10, 30, tzinfo=UTC),
                datetime(2027, 1, 1, 10, 30, tzinfo=UTC),
            ],
        )
        self.assertEqual(
            latest_slot(values, datetime(2026, 12, 14, tzinfo=UTC)),
            datetime(2026, 12, 11, 10, 30, tzinfo=UTC),
        )

    def test_dst_gap_skips_nonexistent_day_instead_of_shifting_time(self):
        values = self.values(timezone="America/New_York", local_time="02:30")
        self.assertIsNone(local_slot(values, date(2026, 3, 8)))
        self.assertEqual(
            next_slots(values, datetime(2026, 3, 8, 0, tzinfo=UTC), 1)[0],
            datetime(2026, 3, 9, 6, 30, tzinfo=UTC),
        )
        self.assertEqual(
            latest_slot(values, datetime(2026, 3, 8, 12, tzinfo=UTC)), datetime(2026, 3, 7, 7, 30, tzinfo=UTC)
        )

    def test_dst_fold_runs_first_occurrence_only_even_after_restart(self):
        values = self.values(timezone="America/New_York", local_time="01:30")
        self.assertEqual(local_slot(values, date(2026, 11, 1)), datetime(2026, 11, 1, 5, 30, tzinfo=UTC))
        after = datetime(2026, 11, 1, 5, 45, tzinfo=UTC)
        self.assertEqual(next_slots(values, after, 1)[0], datetime(2026, 11, 2, 6, 30, tzinfo=UTC))
        self.assertEqual(
            latest_slot(values, datetime(2026, 11, 1, 6, 45, tzinfo=UTC)),
            datetime(2026, 11, 1, 5, 30, tzinfo=UTC),
        )

    def test_quiet_wraps_midnight_and_honors_end_boundary(self):
        self.assertTrue(in_quiet(self.values(local_time="22:00")))
        self.assertTrue(in_quiet(self.values(local_time="06:59")))
        self.assertFalse(in_quiet(self.values(local_time="07:00")))
        self.assertTrue(in_quiet(self.values(), datetime(2026, 12, 11, 15, tzinfo=UTC)))
        self.assertFalse(in_quiet(self.values(quiet_enabled=False, local_time="22:00")))

    def test_invalid_clocks_zones_and_unbounded_preview_are_rejected(self):
        for value in ("24:00", "8:00", "10:60", "", None):
            with self.assertRaises(CnbError):
                clock_value(value)
        with self.assertRaises(CnbError):
            next_slots(self.values(timezone="Invalid/Zone"), datetime.now(UTC))
        with self.assertRaises(CnbError):
            in_quiet(self.values(quiet_start="00:00", quiet_end="00:00"))
        with self.assertRaises(ValueError):
            next_slots(self.values(), datetime.now(UTC), 100)
        with self.assertRaises(ValueError):
            next_slots(self.values(), datetime(2026, 12, 11))
