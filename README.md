# একবারের সেটআপ (এরপর সব স্বয়ংক্রিয়)

1. এই ফোল্ডারের সবকিছু একটা **private** GitHub রিপোতে আপলোড করুন (`.github` সহ)।
2. Settings → Secrets and variables → Actions-এ শুধু `APP_ENV` দিন (`video_engine/.env.example` পূরণ করে)।
3. Actions → Run workflow চাপুন।

Lightning AI লাগে না। সবকিছু GitHub Actions-এ চলে।

## প্ল্যাটফর্মের সীমাবদ্ধতা
- YouTube: API অডিট পাসের আগে ভিডিও private থাকতে পারে। পরে `YOUTUBE_PRIVACY=public` দিন। OAuth অ্যাপ "In production" করুন।
- TikTok (ঐচ্ছিক): ইনবক্সে যায়, নিজে Post চাপতে হয়।
- Facebook Page ও Instagram Business অ্যাকাউন্ট লাগে। টোকেন বাতিল হলে `APP_ENV` আপডেট করতে হবে।
- YouTube refresh token পেতে কম্পিউটারে একবার `video_engine/get_youtube_token.py` চালাতে হবে।
