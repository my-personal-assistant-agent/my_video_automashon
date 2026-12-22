"""আসন্ন বাংলাদেশি/বাঙালি উপলক্ষ"""
import datetime

FIXED = {(1, 1): "ইংরেজি নববর্ষ", (2, 13): "পহেলা ফাল্গুন", (2, 14): "ভ্যালেন্টাইন্স ডে",
         (2, 21): "ভাষা শহীদ দিবস", (3, 17): "বঙ্গবন্ধুর জন্মদিন / শিশু দিবস", (3, 26): "স্বাধীনতা দিবস",
         (4, 14): "পহেলা বৈশাখ", (5, 1): "মে দিবস", (5, 8): "রবীন্দ্র জয়ন্তী (আনুমানিক)",
         (5, 25): "নজরুল জয়ন্তী (আনুমানিক)", (8, 15): "জাতীয় শোক দিবস", (10, 5): "শিক্ষক দিবস",
         (12, 16): "বিজয় দিবস", (12, 14): "শহীদ বুদ্ধিজীবী দিবস", (12, 31): "বছরের শেষ রাত"}
HIJRI = {(9, 1): "রমজান শুরু", (10, 1): "ঈদুল ফিতর", (12, 10): "ঈদুল আযহা", (1, 10): "আশুরা",
         (8, 15): "শবে বরাত", (9, 27): "শবে কদর (আনুমানিক)"}

def nth_weekday(year, month, weekday, n):
    d = datetime.date(year, month, 1)
    d += datetime.timedelta((weekday - d.weekday()) % 7 + 7 * (n - 1))
    return d

def upcoming(today=None, days=14):
    today = today or datetime.date.today()
    found = []
    for offset in range(-1, days + 1):
        d = today + datetime.timedelta(offset)
        names = []
        if (d.month, d.day) in FIXED:
            names.append(FIXED[(d.month, d.day)])
        if d == nth_weekday(d.year, 5, 6, 2):
            names.append("মা দিবস")
        if d == nth_weekday(d.year, 6, 6, 3):
            names.append("বাবা দিবস")
        if d == nth_weekday(d.year, 8, 6, 1):
            names.append("বন্ধু দিবস")
        try:
            from hijri_converter import Gregorian
            h = Gregorian(d.year, d.month, d.day).to_hijri()
            if (h.month, h.day) in HIJRI:
                names.append(HIJRI[(h.month, h.day)] + " (আনুমানিক, চাঁদ দেখার ওপর নির্ভর)")
        except Exception:
            pass
        found += [{"name": n, "date": d.isoformat(), "in_days": offset} for n in names]
    return found
