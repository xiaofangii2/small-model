#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import sys
import time
import threading
import webview

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
HTML_INDEX = os.path.join(ASSETS_DIR, "html", "index.html")

def main():
    host = os.environ.get("XENON_HOST", "127.0.0.1")
    port = os.environ.get("XENON_PORT", "17328")
    url = f"http://{host}:{port}/"

    # 等待后端 Flask 就绪
    import urllib.request
    for _ in range(60):
        try:
            urllib.request.urlopen(url, timeout=1)
            break
        except Exception:
            time.sleep(0.5)

    webview.create_window(
        "Xenon 控制台",
        url,
        width=1100,
        height=760,
        min_size=(360, 640),
        resizable=True,
    )
    webview.start()

if __name__ == "__main__":
    main()