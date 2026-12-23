"""নিজের Messenger PSID খুঁজে বের করা। আগে ফেসবুকে নিজের Page-কে যেকোনো একটা মেসেজ দিন (যেমন "hi"), তারপর এটা চালান।
ফল Telegram-এ যায় (কনফিগার থাকলে), না থাকলে এখানে ছাপা হয়।"""
import os, requests

E = os.environ.get
ver = E("META_API_VERSION") or "v26.0"
page = E("FB_PAGE_ID") or "me"
r = requests.get(f"https://graph.facebook.com/{ver}/{page}/conversations", timeout=30, params={
    "fields": "participants{id,name},updated_time", "limit": 10, "platform": "messenger",
    "access_token": E("FB_PAGE_TOKEN")})
if not r.ok:
    raise SystemExit(f"ব্যর্থ: HTTP {r.status_code} {r.text[:300]}")
lines = []
for c in r.json().get("data", []):
    for p in c.get("participants", {}).get("data", []):
        if p["id"] != E("FB_PAGE_ID"):
            lines.append(f"{p.get('name')}  →  MESSENGER_PSID={p['id']}   (শেষ কথোপকথন: {c.get('updated_time')})")
text = "Messenger যোগাযোগ-তালিকা (নিজের নামটা খুঁজুন):\n" + ("\n".join(lines) if lines else "কেউ নেই; আগে Page-কে একটা মেসেজ দিন")
tg, chat = E("TELEGRAM_BOT_TOKEN"), E("TELEGRAM_CHAT_ID")
if tg and chat:
    requests.post(f"https://api.telegram.org/bot{tg}/sendMessage", data={"chat_id": chat, "text": text}, timeout=30)
    print(f"{len(lines)}টা নাম Telegram-এ পাঠানো হয়েছে")
else:
    print(text)
