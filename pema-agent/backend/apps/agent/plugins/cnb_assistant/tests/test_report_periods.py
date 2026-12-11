import unittest
from datetime import UTC, date, datetime, timedelta

from cnb_assistant.domain import CnbError
from cnb_assistant.report_intents import report_request
from cnb_assistant.report_periods import resolve_period


class ReportingPeriods(unittest.TestCase):
    def test_explicit_report_requests(self):
        for message in [
            "Báo cáo tuần này",
            "Tổng hợp báo cáo dự án",
            "Tôi muốn xem báo cáo tháng trước",
            "Tạo báo cáo hiện trạng cho tôi",
            "Tổng hợp báo cáo các việc chưa hoàn thành",
            "Báo cáo các việc không có hạn",
        ]:
            with self.subTest(message=message):
                self.assertTrue(report_request(message))

    def test_reports_require_current_action_not_quotes_negation_or_explanation(self):
        for message in [
            "Báo cáo là gì?",
            "Hướng dẫn tạo báo cáo",
            "Ví dụ: tạo báo cáo",
            "“tạo báo cáo”",
            "Đừng tạo báo cáo",
            "Tạo báo cáo nhưng không lưu",
            "Trong tài liệu có yêu cầu tạo báo cáo",
            "Hôm qua đã yêu cầu tạo báo cáo",
            "Bạn có biết gì về báo cáo?",
        ]:
            with self.subTest(message=message):
                self.assertFalse(report_request(message))

    def test_daily_uses_project_timezone_and_exclusive_end(self):
        value = resolve_period(
            datetime(2026, 12, 12, tzinfo=UTC),
            "Asia/Ho_Chi_Minh",
            kind="daily",
            anchor_date=date(2026, 12, 11),
        )
        self.assertEqual(value.start.astimezone(UTC), datetime(2026, 12, 10, 17, tzinfo=UTC))
        self.assertEqual(value.end.astimezone(UTC), datetime(2026, 12, 11, 17, tzinfo=UTC))

    def test_iso_week_across_year_and_previous(self):
        at = datetime(2027, 1, 3, 12, tzinfo=UTC)
        current = resolve_period(at, "UTC", kind="weekly")
        self.assertEqual(current.key, "weekly:2026-W53")
        self.assertEqual(current.start.date(), date(2026, 12, 28))
        self.assertEqual(resolve_period(at, "UTC", kind="weekly", previous=True).end, current.start)
        self.assertEqual(resolve_period(at, "UTC", period=current.key), current)

    def test_leap_month_and_previous_year(self):
        value = resolve_period(
            datetime(2028, 3, 2, tzinfo=UTC), "UTC", kind="monthly", anchor_date=date(2028, 2, 19)
        )
        self.assertEqual(value.end - value.start, timedelta(days=29))
        self.assertEqual(
            resolve_period(datetime(2027, 1, 2, tzinfo=UTC), "UTC", kind="monthly", previous=True).key,
            "monthly:2026-12",
        )

    def test_dst_local_days_are_not_assumed_24_hours(self):
        for anchor, hours in [(date(2026, 3, 8), 23), (date(2026, 11, 1), 25)]:
            with self.subTest(anchor=anchor):
                value = resolve_period(
                    datetime(2026, 12, 12, tzinfo=UTC), "America/New_York", kind="daily", anchor_date=anchor
                )
                self.assertEqual(
                    value.end.astimezone(UTC) - value.start.astimezone(UTC), timedelta(hours=hours)
                )

    def test_invalid_future_conflicting_and_overflow_inputs(self):
        at = datetime(2026, 12, 12, tzinfo=UTC)
        for options in [
            dict(kind="daily", anchor_date=date(2026, 12, 13)),
            dict(kind="weekly", anchor_date=date(2026, 12, 15)),
            dict(period="daily:2026-02-30"),
            dict(period="weekly:2026-W99"),
            dict(kind="snapshot", previous=True),
            dict(kind="snapshot", anchor_date=date(2026, 1, 1)),
            dict(kind="daily", anchor_date=date(2026, 1, 1), previous=True),
            dict(period="x", kind="daily"),
            dict(kind="daily", anchor_date=date.min, previous=True),
            dict(kind="monthly", anchor_date=date.max),
        ]:
            with self.subTest(options=options), self.assertRaises(CnbError):
                resolve_period(at, "UTC", **options)
        with self.assertRaises(CnbError):
            resolve_period(at, "bad/zone", kind="daily")

    def test_legacy_labels_do_not_claim_calendar_activity(self):
        value = resolve_period(datetime(2026, 12, 12, tzinfo=UTC), "UTC", period="daily:test")
        self.assertEqual(value.kind, "legacy_snapshot")
        self.assertIsNone(value.start)
        with self.assertRaises(ValueError):
            resolve_period(datetime(2026, 12, 12), "UTC", kind="daily")
