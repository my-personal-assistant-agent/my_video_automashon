"""নতুন বিষয় বাছাই: সাধারণ প্রশ্ন-শব্দ মিললে বাতিল নয়, আর রান থামে না"""
import unittest
from unittest import mock
import memory
from explainer import writer

PAST = ["How does WiFi work"]

class TopicTests(unittest.TestCase):
    def test_question_words_are_not_a_repeat(self):
        self.assertFalse(memory.similar("How does GPS work", PAST[0]))
        self.assertFalse(memory.similar("জিপিএস কীভাবে কাজ করে", "ওয়াইফাই কীভাবে কাজ করে"))
        self.assertTrue(memory.similar("How WiFi works", PAST[0]))

    def pick(self, topics):
        replies = iter({"topic": t} for t in topics)
        with mock.patch.object(writer, "_llm", lambda *a, **k: next(replies)), \
             mock.patch.object(writer.knowledge, "playbook_for", lambda *a: {}):
            return writer.pick_topic(["phone battery heat"], {})

    def test_close_topic_is_used_instead_of_stopping(self):
        self.assertEqual(self.pick(["phone battery heat reasons"] * 6)["topic"], "phone battery heat reasons")

    def test_exact_repeat_is_still_refused(self):
        with self.assertRaises(RuntimeError):
            self.pick(["phone battery heat"] * 6)

if __name__ == "__main__":
    unittest.main()
