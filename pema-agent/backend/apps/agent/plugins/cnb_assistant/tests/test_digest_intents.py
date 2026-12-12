"""Recurring intent grammar does not grant access or perform any durable action."""

import unittest
from copy import deepcopy
from datetime import UTC, datetime

from cnb_assistant.digest_calendar import next_slots
from cnb_assistant.digest_intents import digest_request, parse_digest


class DigestIntents(unittest.TestCase):
    def setUp(self):
        self.projects = [{"id": "a", "title": "Dự án Một"}, {"id": "b", "title": "SYNTHETIC Beta"}]

    def parse(self, message, **kwargs):
        return parse_digest(message, self.projects, timezone=kwargs.get("timezone", "Asia/Ho_Chi_Minh"))

    def test_daily_snapshot_has_exact_scope_time_and_is_always_disabled(self):
        for prefix in ("Mỗi ngày lúc 08:00", "Tôi muốn mỗi sáng8h", "Hằng ngày lúc 8giờ"):
            with self.subTest(prefix=prefix):
                result = self.parse(prefix + " báo tôi các việc chờ dự án Dự án Một")
                values = result["proposal"]
                self.assertEqual(values["project_ids"], ["a"])
                self.assertEqual((values["cadence"], values["local_time"]), ("daily", "08:00"))
                self.assertEqual((values["report_kind"], values["previous"]), ("snapshot", False))
                self.assertFalse(values["enabled"])
                self.assertNotIn("identity_id", values)
                self.assertNotIn("route", values)

    def test_weekly_multiple_projects_previous_period_and_calendar_next_slots(self):
        values = self.parse(
            "Mỗi tuần thứ Hai lúc 9h30 gửi tôi báo cáo tuần trước dự án Dự án Một; SYNTHETIC Beta"
        )["proposal"]
        self.assertEqual(values["project_ids"], ["a", "b"])
        self.assertEqual((values["cadence"], values["weekday"], values["local_time"]), ("weekly", 0, "09:30"))
        self.assertEqual((values["report_kind"], values["previous"]), ("weekly", True))
        self.assertEqual(
            next_slots(values, datetime(2026, 12, 12, tzinfo=UTC))[0],
            datetime(2026, 12, 14, 2, 30, tzinfo=UTC),
        )

    def test_every_weekday_and_numeric_day_resolves_without_guessing(self):
        for day, expected in (
            ("thứ Hai", 0),
            ("thứ 3", 1),
            ("thứ Tư", 2),
            ("thứ5", 3),
            ("thứ Sáu", 4),
            ("thứ Bảy", 5),
            ("Chủ Nhật", 6),
        ):
            with self.subTest(day=day):
                values = self.parse(f"Mỗi {day} lúc 12:05 báo cáo tháng trước dự án SYNTHETIC Beta")[
                    "proposal"
                ]
                self.assertEqual((values["cadence"], values["weekday"]), ("weekly", expected))
                self.assertEqual((values["report_kind"], values["previous"]), ("monthly", True))

    def test_report_kind_current_and_previous_do_not_follow_schedule_cadence(self):
        for phrase, expected in (
            ("ngày hôm qua", ("daily", True)),
            ("ngày hiện tại", ("daily", False)),
            ("tuần này", ("weekly", False)),
            ("tháng hiện tại", ("monthly", False)),
            ("tình hình hiện tại", ("snapshot", False)),
        ):
            with self.subTest(phrase=phrase):
                values = self.parse(f"Mỗi ngày 08:00 báo cáo {phrase} dự án Dự án Một")["proposal"]
                self.assertEqual((values["report_kind"], values["previous"]), expected)
                self.assertEqual(values["cadence"], "daily")

    def test_missing_ambiguous_scope_timezone_or_clock_never_produces_a_schedule(self):
        for message in (
            "Mỗi sáng 8h báo tôi các việc chờ",
            "Mỗi tuần lúc 8h báo cáo tuần trước dự án Dự án Một",
            "Mỗi ngày 24:00 báo tôi tình hình dự án Dự án Một",
            "Mỗi ngày 08:60 báo tôi tình hình dự án Dự án Một",
            "Mỗi sáng 18h báo tôi tình hình dự án Dự án Một",
            "Mỗi ngày 08:00 báo tôi tình hình dự án Unknown",
            "Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một; Dự án Một",
            "Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một;",
            "Mỗi ngày 08:00 báo cáo tình hình dự án Dự án Một và SYNTHETIC Beta",
        ):
            with self.subTest(message=message):
                self.assertTrue(digest_request(message))
                self.assertIn("clarify", self.parse(message))
        self.assertIn(
            "clarify", self.parse("Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một", timezone="Bad/Zone")
        )

    def test_negation_quotation_help_and_described_requests_never_create(self):
        for prefix in (
            "Đừng ",
            "Không ",
            "Chưa ",
            "Hủy ",
            "Ví dụ ",
            "Cách dùng: ",
            "Anh ấy đã bảo ",
            "Trong tài liệu ghi ",
            '"',
            "Hôm qua tôi đã yêu cầu ",
        ):
            with self.subTest(prefix=prefix):
                result = self.parse(prefix + "Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một")
                self.assertIn("clarify", result)
        for suffix in (" rồi gửi nhóm AgentTest", " và bật ngay", " rồi nhắn người A"):
            self.assertIn("clarify", self.parse("Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một" + suffix))

    def test_names_preserve_diacritics_and_duplicate_titles_or_overbudget_are_rejected(self):
        self.projects += [{"id": "c", "title": "Du an Mot"}]
        self.assertEqual(
            self.parse("Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một")["proposal"]["project_ids"], ["a"]
        )
        self.projects += [{"id": "d", "title": "DỰ ÁN MỘT"}]
        self.assertIn("clarify", self.parse("Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một"))
        self.projects = [{"id": str(n), "title": f"SYNTHETIC{n}"} for n in range(5)]
        self.assertIn(
            "clarify",
            self.parse(
                "Mỗi ngày 08:00 báo tôi tình hình dự án " + "; ".join(p["title"] for p in self.projects)
            ),
        )

    def test_one_off_and_ordinary_questions_are_not_recurring_commands_and_input_is_unchanged(self):
        for message in (
            "Báo cáo tuần trước dự án Dự án Một",
            "Nhắc tôi sau 10 phút",
            "Dự án Dự án Một thế nào?",
            "Hỏi A trong nhóm AgentTest: ngày mai họp không?",
        ):
            with self.subTest(message=message):
                self.assertFalse(digest_request(message))
                self.assertIsNone(self.parse(message))
        before = deepcopy(self.projects)
        self.parse("Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một")
        self.assertEqual(self.projects, before)
        self.assertIn("clarify", self.parse("Mỗi ngày 08:00 báo tôi tình hình dự án " + "x" * 2000))
        self.assertIn("clarify", self.parse("x" * 2000 + " Mỗi ngày 08:00 báo tôi tình hình dự án Dự án Một"))
