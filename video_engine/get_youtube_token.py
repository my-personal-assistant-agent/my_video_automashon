# নিজের কম্পিউটারে (ব্রাউজার আছে এমন) একবার চালান। client_secret.json পাশে রাখুন।
from google_auth_oauthlib.flow import InstalledAppFlow
flow = InstalledAppFlow.from_client_secrets_file(
    "client_secret.json", ["https://www.googleapis.com/auth/youtube." + s for s in ("upload", "readonly")]
    + ["https://www.googleapis.com/auth/yt-analytics.readonly"])
c = flow.run_local_server(port=0, prompt="consent", access_type="offline")
print("YOUTUBE_REFRESH_TOKEN=" + c.refresh_token)
