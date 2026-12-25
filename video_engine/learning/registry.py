"""LangGraph/LangChain এজেন্টে সব টুল একসাথে দিতে: from tools.registry import ALL_TOOLS"""
from tools import upload_tools, notify_tools, music_tools, audio_tools, image_tools, hf_tools

ALL_TOOLS = [t for m in (upload_tools, notify_tools, music_tools, audio_tools, image_tools, hf_tools) for t in m.TOOLS]
