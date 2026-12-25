"""লার্নিং লুপ (বিকেলের রান): ফল বিশ্লেষণ → মালিকের নোট → আগের আপলোড যাচাই।
আলাদাভাবে চালাতে (video_engine ফোল্ডার থেকে): python -m learning.loop"""
import compliance
from learning import analytics, human
from tools.net import safe
from tools.notify_tools import notify

def run():
    for step in (analytics.run, human.load, compliance.watch_recent):
        try:
            step()
        except Exception as e:
            notify(f"❌ {step.__module__}.{step.__name__} ব্যর্থ: {safe(e)}")

if __name__ == "__main__":
    run()
