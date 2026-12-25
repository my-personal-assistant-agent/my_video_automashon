"""ছোট সাধারণ সহায়ক: এরর থেকে টোকেন লুকানো, HTTP যাচাই, Meta Graph ঠিকানা, একাধিক key পড়া"""
import os, re

E = os.environ.get

def safe(err):
    """এরর মেসেজ থেকে টোকেন লুকানো"""
    s = re.sub(r"(access_token|key)=[^&\s]+", r"\1=***", str(err))
    return re.sub(r"/bot[^/\s]+", "/bot***", s)[:400]

def check(r):
    if not r.ok:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json()

def graph():
    return f"https://graph.facebook.com/{E('META_API_VERSION') or 'v26.0'}"

def numbered(*names, count=3):
    """NAME, NAME_2, NAME_3 থেকে ভরা সেটগুলো"""
    out = []
    for i in range(1, count + 1):
        values = [E(n if i == 1 else f"{n}_{i}") for n in names]
        if all(values):
            out.append(values)
    return out

