import io, os, sys, base64, tarfile
from lightning_sdk import Studio, Machine

def bundle():
    """রিপোর কোড আর APP_ENV সিক্রেট থেকে .env বানিয়ে Studio-তে পাঠায়"""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name in sorted(os.listdir("video_engine")):
            path = os.path.join("video_engine", name)
            if os.path.isfile(path) and name != ".env":
                tar.add(path, arcname=path)
        env = os.environ["APP_ENV"].replace("\r", "").encode()
        info = tarfile.TarInfo("video_engine/.env")
        info.size, info.mode = len(env), 0o600
        tar.addfile(info, io.BytesIO(env))
    return base64.b64encode(buf.getvalue()).decode()

studio = Studio(os.environ.get("STUDIO_NAME") or "video-engine", teamspace=os.environ["TEAMSPACE"],
                user=os.environ["LIGHTNING_USERNAME"], create_ok=True)
mode = "resume" if os.environ.get("MODE") == "resume" else "new"
ok = False
try:
    studio.start(Machine.CPU)
    studio.run(f"echo {bundle()} | base64 -d | tar xz -C ~")
    print(studio.run(f"MODE={mode} bash ~/video_engine/run.sh"))
    ok = True
except Exception as e:   # সিক্রেট যেন লগে না যায়, তাই পুরো মেসেজ ছাপা হয় না
    print("ব্যর্থ:", type(e).__name__, "(Telegram রিপোর্ট দেখুন)")
finally:
    studio.stop()
sys.exit(0 if ok else 1)
