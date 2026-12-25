"""রিপোর্ট পাঠানো: Telegram + Facebook Messenger"""
import os, requests
from langchain_core.tools import tool
from tools.net import safe, check

E = os.environ.get

def _telegram(message, video=None):
    token, chat = E("TELEGRAM_BOT_TOKEN"), E("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return
    base = f"https://api.telegram.org/bot{token}"
    try:
        check(requests.post(f"{base}/sendMessage", timeout=30,
                            data={"chat_id": chat, "text": message[:4000]}))
        if video and os.path.getsize(video) < 50_000_000:
            with open(video, "rb") as f:
                check(requests.post(f"{base}/sendVideo", data={"chat_id": chat},
                                    files={"video": f}, timeout=300))
    except Exception as e:
        print("Telegram:", safe(e))

def notify(message, video=None):
    """রিপোর্ট: Telegram + (MESSENGER_PSID দেওয়া থাকলে) Facebook Messenger; ভিডিও শুধু Telegram-এ"""
    print(message)
    _telegram(message, video)
    try:
        from tools import messenger
        messenger.send(message)
    except Exception as e:
        print("Messenger:", safe(e))

# ---------------- LangGraph টুল ----------------
@tool
def send_report(message: str, video_path: str = "") -> str:
    """মালিককে Telegram/Messenger-এ রিপোর্ট পাঠায়; ভিডিও দিলে Telegram-এ সেটাও।"""
    notify(message, video_path or None)
    return "পাঠানোর চেষ্টা হয়েছে"

TOOLS = [send_report]
