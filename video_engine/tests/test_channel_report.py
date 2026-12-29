"""চ্যানেল অ্যানালিটিক্স: সব রিপোর্ট জোড়া লাগে, একটা ব্যর্থ হলে বাকিগুলো থাকে, না-পাওয়া সংখ্যা শূন্য ধরা হয় না"""
import datetime, unittest
from unittest import mock
from learning import channel_report as cr

def reply(value):
    m = mock.Mock()
    m.execute.return_value = value
    return m

def analytics(**q):
    if q.get("dimensions") == "ageGroup,gender":
        return reply({"columnHeaders": [{"name": n} for n in ("ageGroup", "gender", "viewerPercentage")], "rows": [["age18-24", "male", 61.5]]})
    if q.get("dimensions") == "sharingService":
        raise RuntimeError("not supported")
    if q.get("dimensions") == "video":
        return reply({"columnHeaders": [{"name": "video"}, {"name": "views"}], "rows": [["abc", 900]]})
    if not q.get("dimensions"):
        return reply({"columnHeaders": [{"name": "views"}, {"name": "likes"}], "rows": [[1200, 30]]})
    return reply({})

class ChannelTests(unittest.TestCase):
    def test_collect_and_message(self):
        data, ya = mock.Mock(), mock.Mock()
        data.channels().list.return_value = reply({"items": [{"snippet": {"title": "T", "publishedAt": "2025-01-01T00:00:00Z"},
                                                              "statistics": {"viewCount": "5000", "subscriberCount": "40"}}]})
        data.videos().list.return_value = reply({"items": [{"id": "abc", "snippet": {"title": "সেরা রিল"}, "contentDetails": {"duration": "PT45S"}}]})
        ya.reports().query.side_effect = analytics
        a = cr.collect(data, ya, datetime.date(2026, 12, 28))
        self.assertEqual(a["periods"]["last_7_days"]["total"]["views"], 1200)
        self.assertEqual(a["periods"]["lifetime"]["top_videos"][0]["title"], "সেরা রিল")
        self.assertEqual(list(a["errors"]), ["shared_on"])
        text = cr.message(a)
        self.assertIn("18-24 male 61.5%", text)
        self.assertIn("তথ্য নেই", text)                 # subscribersGained আসেনি

if __name__ == "__main__":
    unittest.main()
