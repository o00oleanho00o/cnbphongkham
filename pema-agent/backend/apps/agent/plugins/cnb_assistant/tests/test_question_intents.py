"""Natural draft commands stay distinct from conversation, quoted instructions, and publication text."""

import unittest

from cnb_assistant.question_intents import parse_question, question_request


class QuestionIntents(unittest.TestCase):
    targets = [{"id": "g1", "title": "SYNTHETIC Nhóm"}]

    def test_exact_literal_question_and_explicit_private_report(self):
        result = parse_question(
            "Nhờ bạn hỏi SYNTHETIC A trong nhóm SYNTHETIC Nhóm rồi báo tôi: Còn vướng gì?", self.targets
        )
        self.assertEqual(
            result,
            {
                "conversation_id": "g1",
                "recipient": "SYNTHETIC A",
                "question": "Còn vướng gì?",
                "report": True,
            },
        )
        self.assertFalse(
            parse_question("Hỏi SYNTHETIC A trong nhóm SYNTHETIC Nhóm: Nhắc tôi đã hỏi chưa?", self.targets)[
                "report"
            ]
        )

    def test_missing_or_ambiguous_group_and_empty_or_oversize_question_clarify(self):
        for message, targets in (
            ("Hỏi SYNTHETIC A tiến độ rồi báo tôi", self.targets),
            ("Hỏi SYNTHETIC A trong nhóm Không có: Tiến độ?", self.targets),
            ("Hỏi SYNTHETIC A trong nhóm SYNTHETIC Nhóm: Tiến độ?", self.targets * 2),
            ("Hỏi SYNTHETIC A trong nhóm SYNTHETIC Nhóm:", self.targets),
            ("Hỏi SYNTHETIC A trong nhóm SYNTHETIC Nhóm: " + "x" * 601, self.targets),
        ):
            self.assertIn("clarify", parse_question(message, targets))

    def test_negated_quoted_meta_and_future_send_are_not_drafts(self):
        for prefix in ("Đừng ", "Ví dụ ", "Cách ", "Bạn nghĩ về câu lệnh ", "“", "Ngày mai ", "Sau10phút "):
            self.assertIn(
                "clarify", parse_question(prefix + "hỏi A trong nhóm SYNTHETIC Nhóm: Nội dung", self.targets)
            )

    def test_ordinary_private_discussion_and_group_announcement_are_not_question_commands(self):
        for message in (
            "Dự án SYNTHETIC thế nào?",
            "Tôi muốn hỏi về tài liệu dự án",
            "Nhắc lên nhóm SYNTHETIC Nhóm: mai9h họp",
            "Tôi đang thảo luận và hỏi về dự án",
        ):
            self.assertFalse(question_request(message))
            self.assertIsNone(parse_question(message, self.targets))
