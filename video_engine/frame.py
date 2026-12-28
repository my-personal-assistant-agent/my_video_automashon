"""ভিডিওর ফ্রেমের মাপ (কার্টুন/নাটক মোড)। VIDEO_RATIO=16:9 (চওড়া) বা 9:16 (খাড়া, ডিফল্ট)।
CHARACTER_SCALE: চরিত্র ছোট/বড় (যেমন 0.75 দিলে ফ্রেমে জায়গা বেশি)। এক্সপ্লেইনার মোড সবসময় খাড়া।"""
import os

def wide():
    return (os.environ.get("VIDEO_RATIO") or "9:16").strip() == "16:9"

def size():
    return (1920, 1080) if wide() else (1080, 1920)

def character_scale():
    return min(max(float(os.environ.get("CHARACTER_SCALE") or 1), .4), 1.4)
