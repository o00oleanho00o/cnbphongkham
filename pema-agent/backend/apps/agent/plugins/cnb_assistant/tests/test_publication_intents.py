import unittest

from cnb_assistant.publication_intents import parse_publication, publication_request


class PublicationIntents(unittest.TestCase):
    def setUp(self):
        self.targets = [{"id": "a", "title": "AgentTest"}]

    def test_literal_body_and_named_group_need_no_model(self):
        for command in [
            "Nhắc lên nhóm AgentTest: Ngày mai9h họp",
            "Gửi tin nhắn lên nhóm AgentTest Ngày mai9h họp",
            "Gửi vào nhóm AgentTest: Ngày mai9h họp",
        ]:
            with self.subTest(command=command):
                self.assertTrue(publication_request(command))
                self.assertEqual(
                    parse_publication(command, self.targets),
                    {"conversation_id": "a", "public_text": "Ngày mai9h họp"},
                )

    def test_ambiguous_or_unknown_group_requires_web_selection(self):
        for options in [[], self.targets + [{"id": "b", "title": "AgentTest"}]]:
            self.assertEqual(
                parse_publication("Nhắc lên nhóm AgentTest: SYNTHETIC literal", options),
                {"conversation_id": None, "public_text": "SYNTHETIC literal"},
            )
        self.assertEqual(
            parse_publication("Nhắc lên nhóm Unknown message without delimiter", self.targets),
            {"conversation_id": None, "public_text": ""},
        )

    def test_examples_negation_future_send_and_oversized_body_are_not_executed(self):
        for command in [
            "Đừng gửi lên nhóm AgentTest: Xin chào",
            "Ví dụ nhắc lên nhóm AgentTest: Xin chào",
            "Hướng dẫn gửi lên nhóm AgentTest: Xin chào",
            "Ngày mai9h gửi lên nhóm AgentTest: Xin chào",
            "Nhắc lên nhóm AgentTest: " + "x" * 1001,
        ]:
            with self.subTest(command=command):
                self.assertIn("clarify", parse_publication(command, self.targets))
        self.assertIsNone(parse_publication("Xin chào", self.targets))
