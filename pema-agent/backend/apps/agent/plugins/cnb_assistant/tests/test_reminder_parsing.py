import unittest
from datetime import UTC, datetime, timedelta

from cnb_assistant.reminders import parse_reminder


class ReminderParsing(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026, 12, 11, 16, 59, tzinfo=UTC)

    def test_relative_request_across_midnight_uses_original_source_time(self):
        for message in ("nhắc tôi sau 10 phút uống nước", "nhắc tôi sau10phút uống nước"):
            result = parse_reminder(message, self.at)
            self.assertEqual(result["title"], "uống nước")
            self.assertEqual(result["remind_at"].isoformat(), "2026-12-12T00:09:00+07:00")

    def test_explicit_next_day_and_timezone_are_not_browser_local_time(self):
        result = parse_reminder("@Trợ lý nhắc tôi mai9h kiểm tra báo cáo", self.at)
        self.assertEqual(result["remind_at"].isoformat(), "2026-12-12T09:00:00+07:00")
        tokyo = parse_reminder("nhắc tôi ngày mai 8h họp", self.at, "Asia/Tokyo")
        self.assertEqual(tokyo["remind_at"].isoformat(), "2026-12-13T08:00:00+09:00")

    def test_negative_quote_meta_missing_time_and_content_do_not_schedule(self):
        for message in (
            "đừng nhắc tôi sau10phút uống nước",
            "ví dụ nhắc tôi ngày mai8h họp",
            'câu lệnh "nhắc tôi sau10phút uống nước" hoạt động thế nào?',
            "nhắc tôi ngày mai",
            "nhắc tôi sau0phút uống nước",
            "nhắc tôi sau10phút",
            "nhắc tôi 31/02/2026 8h họp",
        ):
            with self.subTest(message=message):
                self.assertIn("clarify", parse_reminder(message, self.at))
        self.assertIsNone(parse_reminder("nhắc mọi người mai9h họp", self.at))
        self.assertIsNone(parse_reminder("thảo luận dự án", self.at))

    def test_hour_and_day_offsets_are_bounded(self):
        self.assertEqual(
            parse_reminder("nhắc mình sau 2 giờ kiểm tra", self.at)["remind_at"], self.at + timedelta(hours=2)
        )
        self.assertIn("clarify", parse_reminder("nhắc tôi sau10000ngày kiểm tra", self.at))

    def test_relative_offsets_are_elapsed_time_across_dst_changes(self):
        spring = datetime(2026, 3, 8, 6, 30, tzinfo=UTC)
        result = parse_reminder("nhắc mình sau 2 giờ kiểm tra", spring, "America/New_York")
        self.assertEqual(result["remind_at"].astimezone(UTC), spring + timedelta(hours=2))
        autumn = datetime(2026, 11, 1, 4, 30, tzinfo=UTC)
        result = parse_reminder("nhắc tôi sau 2 giờ kiểm tra", autumn, "America/New_York")
        self.assertEqual(result["remind_at"].astimezone(UTC), autumn + timedelta(hours=2))

    def test_described_or_ambiguous_requests_clarify_without_a_reminder(self):
        for message in (
            "Cô ấy nhắc tôi ngày mai 8h kiểm tra biên bản",
            "Hôm qua tôi đã nhắc mình ngày mai 8h kiểm tra",
            "nhắc tôi sau10phút hoặc sau20phút uống nước",
            "nhắc tôi ngày mai8h hoặc9h kiểm tra",
            "nhắc tôi mỗi ngày từ ngày mai8h kiểm tra",
        ):
            with self.subTest(message=message):
                self.assertIn("clarify", parse_reminder(message, self.at))

    def test_polite_alias_and_literal_negation_in_title_are_supported(self):
        result = parse_reminder("Làm ơn nhắc mình ngày mai 8h30 đừng quên gửi biên bản", self.at)
        self.assertEqual(result["title"], "đừng quên gửi biên bản")
        self.assertEqual(result["remind_at"].isoformat(), "2026-12-12T08:30:00+07:00")

    def test_dst_gap_and_ambiguous_wall_clock_need_clarification(self):
        for message, at in (
            ("nhắc tôi ngày mai 2h30 kiểm tra", datetime(2026, 3, 7, 16, tzinfo=UTC)),
            ("nhắc tôi ngày mai 1h30 kiểm tra", datetime(2026, 10, 31, 16, tzinfo=UTC)),
        ):
            with self.subTest(message=message, at=at):
                self.assertIn("clarify", parse_reminder(message, at, "America/New_York"))
