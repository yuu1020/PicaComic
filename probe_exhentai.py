# -*- coding: utf-8 -*-
"""探测 exhentai 对不同 cookie 组合的响应, 确认 igneous 是否为必需"""
import requests, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

CASES = [
    ("无任何 cookie", "https://exhentai.org/", {}),
    ("仅 nw=1", "https://exhentai.org/", {"nw": "1"}),
    ("伪造 ipb_member_id (无 igneous)", "https://exhentai.org/",
     {"ipb_member_id": "1234567", "ipb_pass_hash": "0" * 32}),
    ("带伪造 igneous", "https://exhentai.org/",
     {"ipb_member_id": "1234567", "ipb_pass_hash": "0" * 32, "igneous": "abcdefg"}),
    ("e-hentai 首页(对照)", "https://e-hentai.org/", {}),
]

for name, url, cookies in CASES:
    try:
        r = requests.get(url, headers={"User-Agent": UA}, cookies=cookies,
                         timeout=15, allow_redirects=False)
        body_head = r.text[:80].replace("\n", " ") if r.text else "(空)"
        print(f"{name:32s} HTTP {r.status_code}  len={len(r.content):6d}  {body_head!r}")
        sc = r.headers.get("set-cookie", "")
        if sc:
            print(f"{'':32s}   set-cookie: {sc[:100]}")
    except Exception as e:
        print(f"{name:32s} {type(e).__name__}: {e}")