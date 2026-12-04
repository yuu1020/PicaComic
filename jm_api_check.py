# -*- coding: utf-8 -*-
"""
PicaComic (JM Comic / 禁漫) API 有效性校验脚本
完全复刻 APK 内置逻辑 (lib/network/jm_network/*):
  1. 域名分发服务器 (newsvr-2025.txt) 下载 + AES-ECB 解密 -> 最新 API 域名
  2. API 域名可用性: POST /login, 401 = 可用 (与 selectDomain 一致)
  3. version.json (app 版本号, 用于 tokenparam)
  4. 真实数据链路: GET /promate?page=0 -> JSON -> data AES 解密
  5. 图片 CDN 可达性
  6. web 域名可达性
"""
import hashlib
import base64
import json
import sys
import io
import time as _time
import requests
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# ===== APK 内置常量 (lib/network/jm_network/jm_network.dart, headers.dart, base.dart) =====
JM_AUTH_KEY = "18comicAPPContent"          # _jmAuthKey, token 生成
JM_SECRET = "185Hcomic3PAPP7R"             # kJmSecret, data 解密
DOMAIN_SECRET = "diosfjckwpqpdfjkvnqQjsik"  # domainSecret charCodes, 24 chars
BUILT_IN_DOMAINS = [
    "www.cdnutc.club",
    "www.cdnutc.cc",
    "www.cdngwc.net",
    "www.cdngwc.club",
]
LEGACY_DOMAINS = ["www.cdnhjk.net"]  # 4.2.11 原内置, 已不在官方列表
DOMAIN_URLS = [
    "https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt",
    "https://rup4a04-c01.tos-ap-southeast-1.bytepluses.com/newsvr-2025.txt",
    "https://rup4a04-c03.tos-cn-beijing.bytepluses.com.cn/newsvr-2025.txt",
]
BUILT_IN_IMG_URLS = [
    "https://cdn-msp.jmdanjonproxy.vip",
    "https://cdn-msp2.jmdanjonproxy.vip",
    "https://cdn-msp.jmapiproxy3.cc",
    "https://cdn-msp2.jmapiproxy2.cc",
    "https://cdn-msp3.jmapiproxy3.cc",
]
WEB_DOMAIN = "https://18comic.vip"
APP_VERSION = "2.1.14"                     # 更新后 settings[89] (原 2.1.12)
JM_PKG = "com.example.app"
UA = ("Mozilla/5.0 (Linux; Android 10; K; wv) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36")
IMG_UA = "Dalvik/2.1.0 (Linux; Android 10; K)"

TIMEOUT = 12
report = {"checked_at": _time.strftime("%Y-%m-%d %H:%M:%S"), "sections": {}}


def base_headers():
    return {
        "Accept": "*/*",
        "Accept-Encoding": "gzip, deflate",
        "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7",
        "Connection": "keep-alive",
        "Origin": "https://localhost",
        "Referer": "https://localhost/",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "cross-site",
        "X-Requested-With": JM_PKG,
        "User-Agent": UA,
    }


def api_headers(ts, post=False):
    h = base_headers()
    token = hashlib.md5(f"{ts}{JM_AUTH_KEY}".encode()).hexdigest()
    h.update({
        "Authorization": "Bearer",
        "Sec-Fetch-Storage-Access": "active",
        "token": token,
        "tokenparam": f"{ts},{APP_VERSION}",
        "user-agent": UA,
    })
    if post:
        h["Content-Type"] = "application/x-www-form-urlencoded"
    return h


def trim_plain(text):
    """复刻 Dart convertData 末尾截断逻辑"""
    i = len(text) - 1
    while i >= 0 and text[i] not in ('}', ']'):
        i -= 1
    return text[:i + 1]


def convert_data(payload, secret):
    """复刻 JmNetwork.convertData: md5(secret) hex 作 AES-256-ECB key"""
    key = hashlib.md5(secret.encode()).hexdigest().encode()  # 32B ASCII
    data = base64.b64decode(payload) if isinstance(payload, str) else payload
    if len(data) % 16 != 0:
        raise ValueError("ciphertext not block-aligned")
    dec = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    pt = dec.update(data) + dec.finalize()
    # PKCS7 unpad (与 jmcomic decode_resp_data 一致)
    if pt and 0 < pt[-1] <= 16:
        pt = pt[:-pt[-1]]
    return trim_plain(pt.decode("utf-8", errors="ignore"))


def sec():
    return _time.strftime("%H:%M:%S", _time.localtime())


def ok(msg):
    print(f"  [OK]   {msg}")


def bad(msg):
    print(f"  [FAIL] {msg}")


# ===== 1. 域名分发服务器 =====
print(f"== [{sec()}] 1. 域名分发服务器 (newsvr-2025.txt) ==")
distrib = []
for url in DOMAIN_URLS:
    tag = url.split("//")[1].split("/")[0]
    try:
        r = requests.get(url, timeout=TIMEOUT, headers=base_headers())
        if r.status_code != 200:
            bad(f"{tag}: HTTP {r.status_code}")
            continue
        raw = r.text
        # 复刻 jmcomic req_api_domain_server: 去掉开头非 ASCII 字符 (含 BOM)
        while raw and not raw[0].isascii():
            raw = raw[1:]
        try:
            plain = convert_data(raw.strip(), DOMAIN_SECRET)
            data = json.loads(plain)
            servers = data.get("Server") or []
            # 复刻 parseJmApiDomains: 去协议/斜杠、去重、最多 4 个
            doms = []
            for it in servers:
                d = str(it).strip().lower()
                for p in ("https://", "http://"):
                    if d.startswith(p):
                        d = d[len(p):]
                d = d.rstrip("/")
                if d and "/" not in d and d not in doms:
                    doms.append(d)
                if len(doms) >= 4:
                    break
            ok(f"{tag}: HTTP 200, Server -> {doms}")
            if doms and not distrib:
                distrib = doms
        except Exception as e:
            bad(f"{tag}: HTTP 200 但解密失败: {e}")
    except Exception as e:
        bad(f"{tag}: {type(e).__name__}: {e}")
report["sections"]["domain_distributor"] = {
    "urls": DOMAIN_URLS, "resolved_domains": distrib,
    "built_in": BUILT_IN_DOMAINS,
}

# ===== 2. API 域名可用性 (POST /login -> 401 = 可用) =====
print(f"\n== [{sec()}] 2. API 域名可用性 (POST /login, 401=可用) ==")
all_domains = list(dict.fromkeys(BUILT_IN_DOMAINS + LEGACY_DOMAINS + distrib))
domain_status = {}
for dom in all_domains:
    ts = int(_time.time())
    src = ("新内置" if dom in BUILT_IN_DOMAINS else
           "原内置(退役)" if dom in LEGACY_DOMAINS else "分发")
    try:
        r = requests.post(f"https://{dom}/login", data="&",
                          headers=api_headers(ts, post=True), timeout=TIMEOUT)
        body_head = r.text.strip()[:60].replace("\n", " ")
        if r.status_code == 401:
            ok(f"{dom} ({src}): HTTP 401 (API 活着, 未登录)")
            domain_status[dom] = {"ok": True, "status": 401, "src": src}
        elif r.status_code == 200:
            # 可能有 data (登录接口空 body 一般 401; 200 需看内容)
            is_json = body_head.startswith("{")
            (ok if is_json else bad)(f"{dom} ({src}): HTTP 200, JSON={is_json}, {body_head}")
            domain_status[dom] = {"ok": is_json, "status": 200, "src": src, "head": body_head}
        else:
            bad(f"{dom} ({src}): HTTP {r.status_code}, {body_head}")
            domain_status[dom] = {"ok": False, "status": r.status_code, "src": src, "head": body_head}
    except Exception as e:
        bad(f"{dom} ({src}): {type(e).__name__}: {e}")
        domain_status[dom] = {"ok": False, "error": str(e), "src": src}
report["sections"]["api_domains"] = domain_status

alive = [d for d, v in domain_status.items() if v.get("ok")]
primary = alive[0] if alive else (distrib or BUILT_IN_DOMAINS)[0]
print(f"  ==> 首选可用域名: {primary}" if alive else f"  ==> 无完全可用域名, 用 {primary} 继续")

# ===== 3. version.json =====
print(f"\n== [{sec()}] 3. version.json (app 版本号) ==")
ver = None
for dom in [primary] + [d for d in alive if d != primary]:
    try:
        r = requests.get(f"https://{dom}/static/jmapp3apk/version.json",
                         headers=base_headers(), timeout=TIMEOUT)
        if r.status_code == 200:
            j = r.json()
            ver = j.get("version")
            if ver:
                ok(f"{dom}: version={ver}"
                   + ("" if ver == APP_VERSION else f"  (内置: {APP_VERSION}) <- 差异"))
                break
            bad(f"{dom}: 200 但 version 为空")
        else:
            bad(f"{dom}: HTTP {r.status_code}")
    except Exception as e:
        bad(f"{dom}: {type(e).__name__}")
report["sections"]["version_json"] = {"apk_builtin": APP_VERSION, "latest": ver}

# ===== 4. 真实数据链路: GET /categories (AES 解密) =====
# 注: /promote 当前服务端 500 (与客户端无关), 用 /categories 验证链路
print(f"\n== [{sec()}] 4. 数据链路校验 (GET /categories, AES 解密) ==")
promote_ok = False
link_domain = None
for dom in [primary] + [d for d in alive if d != primary]:
    ts = int(_time.time())
    try:
        r = requests.get(f"https://{dom}/categories?page=1",
                         headers=api_headers(ts), timeout=TIMEOUT)
        body = r.text.lstrip("\ufeff").lstrip()
        if r.status_code == 200 and body.startswith("{"):
            j = json.loads(body)
            d = j.get("data")
            if isinstance(d, str) and d:
                plain = convert_data(d, f"{ts}{JM_SECRET}")
                inner = json.loads(plain)
                cats = inner.get("categories", []) if isinstance(inner, dict) else []
                ok(f"{dom}: HTTP 200, JSON+AES 解密成功, 分类数={len(cats)}")
                promote_ok = True
                link_domain = dom
                break
            bad(f"{dom}: 200 但 data 异常")
        elif r.status_code == 401:
            bad(f"{dom}: 401 未登录")
        else:
            bad(f"{dom}: HTTP {r.status_code}, 非 JSON (服务端波动, 试下一线路)")
    except Exception as e:
        bad(f"{dom}: {type(e).__name__}")
report["sections"]["data_link"] = {"domain": link_domain, "ok": promote_ok}

# ===== 5. 图片 CDN =====
print(f"\n== [{sec()}] 5. 图片 CDN 可达性 ==")
img_status = {}
for u in BUILT_IN_IMG_URLS:
    try:
        r = requests.head(u, headers={"User-Agent": IMG_UA, "Accept": "*/*"},
                          timeout=TIMEOUT, allow_redirects=False)
        s = r.status_code
        if s in (200, 301, 302, 403, 404):
            ok(f"{u}: HTTP {s} (服务器在线)")
            img_status[u] = s
        else:
            bad(f"{u}: HTTP {s}")
            img_status[u] = s
    except Exception as e:
        bad(f"{u}: {type(e).__name__}")
        img_status[u] = str(type(e).__name__)
report["sections"]["img_cdn"] = img_status

# ===== 6. web 域名 =====
print(f"\n== [{sec()}] 6. web 域名 {WEB_DOMAIN} ==")
try:
    r = requests.get(WEB_DOMAIN, headers={"User-Agent": UA}, timeout=TIMEOUT)
    ok(f"HTTP {r.status_code}, 长度={len(r.text)}")
    report["sections"]["web_domain"] = {"status": r.status_code}
except Exception as e:
    bad(f"{type(e).__name__}: {e}")
    report["sections"]["web_domain"] = {"error": str(e)}

# ===== 汇总 =====
summary = {
    "distributor_resolved": distrib,
    "built_in_domains": BUILT_IN_DOMAINS,
    "legacy_retired": LEGACY_DOMAINS,
    "needs_update": sorted(set(distrib) - set(BUILT_IN_DOMAINS)) if distrib else [],
    "alive_api_domains": alive,
    "data_link_ok": promote_ok,
    "app_version": {"updated": APP_VERSION, "latest": ver},
}
report["summary"] = summary
with open("jm_api_check_report.json", "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)

print("\n" + "=" * 56)
print("汇总:")
print(f"  分发服务器解析域名: {distrib or '(不可用)'}")
print(f"  更新后内置域名:     {BUILT_IN_DOMAINS}")
print(f"  退役域名:           {LEGACY_DOMAINS}")
print(f"  内置需更新(差集):   {summary['needs_update'] or '(无)'}")
print(f"  可用 API 域名:      {alive or '(无)'}")
print(f"  数据链路(/categories): {'OK' if promote_ok else 'FAIL'}")
print(f"  app 版本:           更新为 {APP_VERSION} / 最新 {ver}")
print("报告已写入 jm_api_check_report.json")
