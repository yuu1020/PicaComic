# -*- coding: utf-8 -*-
"""诊断禁漫主页(/promote)与最新(/latest)失败原因"""
import requests, hashlib, base64, json, time, sys, io
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

UA = ("Mozilla/5.0 (Linux; Android 10; K; wv) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36")


def hdr(ts, ver):
    return {"Accept": "*/*", "Accept-Encoding": "gzip, deflate",
            "Origin": "https://localhost", "Referer": "https://localhost/",
            "X-Requested-With": "com.example.app", "Authorization": "Bearer",
            "token": hashlib.md5(f"{ts}18comicAPPContent".encode()).hexdigest(),
            "tokenparam": f"{ts},{ver}", "user-agent": UA}


def dec(d, ts):
    key = hashlib.md5(f"{ts}185Hcomic3PAPP7R".encode()).hexdigest().encode()
    data = base64.b64decode(d)
    c = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    pt = c.update(data) + c.finalize()
    if 0 < pt[-1] <= 16:
        pt = pt[:-pt[-1]]
    return pt.decode("utf-8", errors="ignore")


DOMAINS = ["www.cdngwc.net", "www.cdnutc.me", "www.cdngwc.club", "www.cdnutc.club", "www.cdnutc.cc"]
ENDPOINTS = [
    ("主页", "/promote?page=0"),
    ("最新", "/latest?page=1"),
    ("最新p0", "/latest?page=0"),
    ("分类", "/categories?page=1"),
]

for dom in DOMAINS:
    print(f"--- {dom}")
    for label, ep in ENDPOINTS:
        ts = int(time.time())
        try:
            r = requests.get(f"https://{dom}{ep}", headers=hdr(ts, "2.1.14"),
                             timeout=12, allow_redirects=True)
            body = r.text.lstrip("\ufeff").lstrip()
            ctype = r.headers.get("content-type", "")[:30]
            if r.status_code == 200 and body.startswith("{"):
                try:
                    j = json.loads(body)
                    d = j.get("data")
                    if isinstance(d, str) and d:
                        inner = json.loads(dec(d, ts))
                        n = len(inner) if isinstance(inner, list) else list(inner)[:3]
                        print(f"   {label:8s} 200 JSON+解密OK → {n}")
                    else:
                        print(f"   {label:8s} 200 data={str(d)[:40]!r}")
                except Exception as e:
                    print(f"   {label:8s} 200 解密失败 {e}")
            else:
                print(f"   {label:8s} {r.status_code} [{ctype}] body={body[:60]!r}")
        except Exception as e:
            print(f"   {label:8s} {type(e).__name__}")