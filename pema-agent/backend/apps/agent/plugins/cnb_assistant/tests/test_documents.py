"""Synthetic transcript structure and locator integrity; no customer documents."""

import unittest

from cnb_assistant.documents import document_chunks, fold


class DocumentChunks(unittest.TestCase):
    def test_long_transcript_preserves_all_lines_and_timestamps(self):
        body = "Synthetic meeting\n\n" + "\n\n".join(
            f"[00:{n // 60:02}:{n % 60:02}] Person: Synthetic discussion {n}. " + "Evidence " * 30
            for n in range(814)
        )
        parts = document_chunks(body)
        lines = body.splitlines()
        self.assertGreater(len(parts), 20)
        self.assertLess(len(parts), 814)
        covered = set()
        for part in parts:
            self.assertEqual(part["quote"], "\n".join(lines[part["line_start"] - 1 : part["line_end"]]))
            covered.update(range(part["line_start"], part["line_end"] + 1))
        self.assertEqual(covered, set(range(1, len(lines) + 1)))

    def test_very_long_single_line_is_split_without_loss(self):
        body = "Synthetic " * 2000
        parts = document_chunks(body)
        self.assertEqual("".join(p["quote"] for p in parts), body)
        self.assertTrue(all(p["line_start"] == p["line_end"] == 1 for p in parts))
        self.assertTrue(all(len(p["quote"]) <= 3600 for p in parts))
        self.assertEqual(fold("Đối soát NHẬP XUẤT TỒN"), "doi soat nhap xuat ton")
