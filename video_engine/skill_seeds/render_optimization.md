# Render Optimization
- একই asset একবার load; প্রতি frame-এ নতুন texture/font নয়।
- সব হিসাব সময় থেকে (deterministic); render-এর ভেতরে LLM নয়।
- শুধু দরকারি asset load; retry সীমিত; log রাখুন।
