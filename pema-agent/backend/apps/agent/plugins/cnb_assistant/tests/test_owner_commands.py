"""Vietnamese command dates use source time, and unclear/negative language never creates work."""

import unittest
from datetime import UTC, datetime

from cnb_assistant.owner_commands import is_owner_command, parse_owner_task


class OwnerCommandParsing(unittest.TestCase):
    def setUp(self):
        self.at = datetime(2026, 12, 11, 14, 37, tzinfo=UTC)

    def test_example_owner_calendar_uses_next_day_vietnam_time(self):
        result = parse_owner_task("@Synthetic lên lịch ngày mai đi họp lúc 9h cho tôi", self.at)
        self.assertEqual(result["title"], "đi họp")
        self.assertEqual(result["due_at"].isoformat(), "2026-12-12T09:00:00+07:00")
        explicit = parse_owner_task("lên lịch họp 12/12/2026 lúc 9:30", self.at)
        self.assertEqual(explicit["due_at"].isoformat(), "2026-12-12T09:30:00+07:00")

    def test_unclear_invalid_and_negative_commands_do_not_create_due_dates(self):
        for message in (
            "lên lịch họp",
            "cách lên lịch ngày mai lúc 9h",
            "lên lịch ngày mai họp",
            "lên lịch ngày mai lúc 25h",
            "lên lịch 31/02/2026 lúc 9h",
            "đừng lên lịch ngày mai 9h",
            "ví dụ lên lịch ngày mai 9h",
            "lên lịch hôm nay lúc 9h",
            "tạo việc cho Chị Lan kiểm kê",
        ):
            with self.subTest(message=message):
                result = parse_owner_task(message, self.at)
                self.assertIn("clarify", result)
                self.assertNotIn("due_at", result)

    def test_work_without_date_and_group_announcement_are_distinct(self):
        work = parse_owner_task("tạo việc kiểm tra dữ liệu", self.at)
        self.assertEqual(work, {"title": "kiểm tra dữ liệu", "due_at": None})
        self.assertTrue(is_owner_command("@Synthetic Nhắc mọi người mai 9h họp"))
        self.assertTrue(is_owner_command("@Synthetic nhắc lên nhóm Synthetic Group mai 9h họp"))
        self.assertFalse(is_owner_command("bạn là ai?"))
