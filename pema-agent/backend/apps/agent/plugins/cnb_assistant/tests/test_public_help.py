"""Public onboarding recognizers do not replace business questions or authorize tools."""

import unittest

from cnb_assistant.public_help import public_reply, question_kind


class PublicHelp(unittest.TestCase):
    def test_natural_identity_variants_with_mentions_accents_and_polite_endings(self):
        for phrase in (
            "@Synthetic bạn là ai vậy?",
            "@Synthetic bạn tên là gì nhỉ?",
            "Giới thiệu bản thân một chút đi",
            "Bạn là ai thế ạ?",
            "who are you?",
            "ban la ai vay",
        ):
            with self.subTest(phrase=phrase):
                self.assertEqual(question_kind(phrase), "identity")

    def test_greeting_and_capabilities_are_distinct(self):
        for phrase in ("Hi", "Xin chào!", "@Synthetic hello", "@Synthetic chào bạn nhé"):
            self.assertEqual(question_kind(phrase), "greeting")
        for phrase in (
            "@Synthetic bạn làm được gì?",
            "bạn có thể làm những gì vậy?",
            "Bạn có thể giúp tôi như thế nào?",
            "hướng dẫn sử dụng trợ lý",
            "what can you do?",
        ):
            self.assertEqual(question_kind(phrase), "capabilities")

    def test_business_requests_and_compound_questions_use_scoped_answer_path(self):
        for phrase in (
            "chào bạn, dự án đang thế nào?",
            "bạn là ai và hãy đọc hồ sơ chủ",
            "Dự án Alpha là gì?",
            "hướng dẫn sử dụng API",
            "nhắc tôi ngày mai họp lúc 9h",
            "Hi, xin gửi hồ sơ riêng",
            "Tôi muốn xem hồ sơ anh Hi",
        ):
            self.assertIsNone(question_kind(phrase))

    def test_help_uses_only_public_persona_and_server_capabilities(self):
        profile = {
            "assistant_name": "SYNTHETIC Helper",
            "assistant_role": "SYNTHETIC role",
            "owner_name": "PRIVATE NAME",
            "private_context": "PRIVATE CONTEXT",
            "private_instructions": "PRIVATE RULES",
            "publications_enabled": True,
        }
        minimal = public_reply("capabilities", profile, {})
        self.assertIn("SYNTHETIC Helper", minimal)
        self.assertNotIn("PRIVATE", minimal)
        self.assertNotIn("Gửi lên nhóm", minimal)
        self.assertNotIn("chat Zalo riêng", minimal)
        self.assertNotIn("Lịch báo cáo", minimal)
        self.assertIn("Ghi lịch công việc chưa phải", minimal)
        enabled = public_reply(
            "capabilities",
            profile,
            {
                "owner_dm_enabled": True,
                "publications_enabled": True,
                "group_questions_enabled": True,
                "reminders_enabled": True,
                "report_generation_enabled": True,
                "digests_enabled": True,
                "public_research_enabled": True,
            },
        )
        for feature in (
            "Gửi lên nhóm",
            "Hỏi & theo dõi",
            "Lịch & nhắc hẹn",
            "Lịch báo cáo",
            "chat Zalo riêng đã bật",
            "Nghiên cứu Web",
        ):
            self.assertIn(feature, enabled)
        self.assertNotIn("PRIVATE", enabled)

    def test_all_public_replies_fit_connector_limit_with_maximum_persona_lengths(self):
        profile = {"assistant_name": "X" * 80, "assistant_role": "Y" * 2000}
        config = {
            flag: True
            for flag in (
                "owner_dm_enabled",
                "publications_enabled",
                "group_questions_enabled",
                "public_research_enabled",
                "reminders_enabled",
                "report_generation_enabled",
                "digests_enabled",
            )
        }
        for kind in ("identity", "greeting", "capabilities"):
            self.assertLessEqual(len(public_reply(kind, profile, config)), 1000)
