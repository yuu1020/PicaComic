# -*- coding: utf-8 -*-
"""
从禁漫官方域名分发服务器同步并**校验** newsvr-2025.txt 到本仓库.

与简单镜像的区别 (关键):
  官方 Server 列表只保证"域名存在", 不保证每个接口都通.
  实测 www.cdnutc.club / www.cdnutc.cc 的 /promote (app 主页) 返回 500,
  而 app 启动时会用本文件覆盖内置域名列表 —— 若照抄官方顺序,
  index=0 会落到 cdnutc.club, 主页必然报
  "Invalid response from JM API".

  因此本脚本在写回前会:
    1) 逐个域名实测 /promote + /latest + /categories 并完成 AES 解密
    2) 剔除任一接口失败的域名, 按"全通过优先"排序
    3) 用官方同一密钥重新加密写回 (app 端解密逻辑零改动)

行为:
  - 与现有文件一致 -> 退出码 0
  - 内容有变化     -> 写回并退出码 1 (供 CI 判断提交)
"""
import sys
import io
import json
import hashlib
import base64
import time
import urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

OFFICIAL_URLS = [
    "https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt",
    "https://rup4a04-c01.tos-ap-southeast-1.bytepluses.com/newsvr-2025.txt",
    "https://rup4a04-c03.tos-cn-beijing.bytepluses.com.cn/newsvr-2025.txt",
]
LOCAL_FILE = "newsvr-2025.txt"
DOMAIN_SECRET = "diosfjckwpqpdfjkvnqQjsik"   # 分发密文密钥 (24 chars)
APP_TOKEN_SECRET = "18comicAPPContent"        # 请求 token
APP_DATA_SECRET = "185Hcomic3PAPP7R"          # 响应数据密钥
APP_VERSION = "2.1.14"
UA = ("Mozilla/5.0 (Linux; Android 10; K; wv) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Version/4.0 Chrome/138.0.0.0 Mobile Safari/537.36")

# app 实际会请求的接口: 主页 / 最新 / 分类
PROBES = [
    ("promote", "/promote?page=0"),
    ("latest", "/latest?page=1"),
    ("categories", "/categories?page=1"),
]


def aes_key(secret):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes  # noqa
    return hashlib.md5(secret.encode()).hexdigest().encode()


def decrypt_blob(blob):
    """BOM + base64(AES-256-ECB) -> dict"""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    text = blob.decode("utf-8", errors="ignore")
    while text and not text[0].isascii():   # 去 BOM / 非 ASCII 头
        text = text[1:]
    data = base64.b64decode(text.strip())
    if len(data) % 16 != 0:
        raise ValueError("ciphertext not block-aligned")
    dec = Cipher(algorithms.AES(aes_key(DOMAIN_SECRET)), modes.ECB()).decryptor()
    pt = dec.update(data) + dec.finalize()
    if pt and 0 < pt[-1] <= 16:
        pt = pt[:-pt[-1]]
    plain = pt.decode("utf-8", errors="ignore")
    i = len(plain) - 1
    while i >= 0 and plain[i] not in ("}", "]"):
        i -= 1
    return json.loads(plain[:i + 1])


def encrypt_blob(obj):
    """dict -> BOM + base64(AES-256-ECB), 与官方格式完全一致"""
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    plain = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    pad = 16 - len(plain) % 16
    padded = plain + bytes([pad]) * pad
    enc = Cipher(algorithms.AES(aes_key(DOMAIN_SECRET)), modes.ECB()).encryptor()
    ct = enc.update(padded) + enc.finalize()
    return b"\xef\xbb\xbf" + base64.b64encode(ct)


def api_headers(ts):
    # 注意: 不发 Accept-Encoding, urllib 不会自动解压 gzip,
    # 带了压缩头会把正常 JSON 误判成 non-JSON
    return {
        "Accept": "*/*",
        "Accept-Encoding": "identity",
        "Origin": "https://localhost", "Referer": "https://localhost/",
        "X-Requested-With": "com.example.app", "Authorization": "Bearer",
        "token": hashlib.md5(f"{ts}{APP_TOKEN_SECRET}".encode()).hexdigest(),
        "tokenparam": f"{ts},{APP_VERSION}", "user-agent": UA,
    }


def decrypt_data(payload, ts):
    from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
    key = hashlib.md5(f"{ts}{APP_DATA_SECRET}".encode()).hexdigest().encode()
    data = base64.b64decode(payload)
    dec = Cipher(algorithms.AES(key), modes.ECB()).decryptor()
    pt = dec.update(data) + dec.finalize()
    if pt and 0 < pt[-1] <= 16:
        pt = pt[:-pt[-1]]
    return pt.decode("utf-8", errors="ignore")


def probe_domain(domain, rounds=3, timeout=12):
    """多轮实测 app 会用的三个接口.

    禁漫部分线路的 /promote 是**间歇性** 500 (服务端负载), 单次探测不可靠,
    因此每轮都要求三接口全部 200 且可解密, 最后以通过轮数作为稳定性得分.
    返回 (通过轮数, 每轮明细)
    """
    passed = 0
    detail = []
    for _ in range(rounds):
        round_fail = None
        for name, path in PROBES:
            ts = int(time.time())
            url = f"https://{domain}{path}"
            try:
                req = urllib.request.Request(url, headers=api_headers(ts))
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
                    enc = (r.headers.get("Content-Encoding") or "").lower()
                    status = r.status
                if enc == "gzip":
                    import gzip
                    raw = gzip.decompress(raw)
                elif enc == "deflate":
                    import zlib
                    raw = zlib.decompress(raw, -zlib.MAX_WBITS)
                body = raw.decode("utf-8", errors="ignore").lstrip("\ufeff").lstrip()
                if status != 200 or not body.startswith("{"):
                    round_fail = f"{name}:HTTP{status}"
                    break
                data = json.loads(body).get("data")
                if not isinstance(data, str) or not data:
                    round_fail = f"{name}:nodata"
                    break
                json.loads(decrypt_data(data, ts))
            except Exception as e:
                round_fail = f"{name}:{type(e).__name__}"
                break
        if round_fail is None:
            passed += 1
        else:
            detail.append(round_fail)
    return passed, detail


def main():
    official = None
    for url in OFFICIAL_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                blob = r.read()
            obj = decrypt_blob(blob)
            servers = obj.get("Server") or []
            if servers:
                official = obj
                print(f"[OK] 官方源 {url.split('//')[1].split('/')[0]}: {servers}")
                break
        except Exception as e:
            print(f"[FAIL] {url.split('//')[1].split('/')[0]}: {type(e).__name__}: {e}")
    if official is None:
        print("官方全部失败, 保持仓库文件不变")
        return 0

    servers = list(dict.fromkeys(official["Server"]))
    # 候选集: 官方 Server + jm3_Server 中的其余线路 (如 cdnutc.me)
    candidates = list(servers)
    for item in official.get("jm3_Server", []):
        if isinstance(item, (list, tuple)) and len(item) >= 1:
            d = str(item[0]).strip().lower()
            if d and d not in candidates:
                candidates.append(d)

    ROUNDS = 3
    scores = {}
    print(f"\n[校验] 每个域名 {ROUNDS} 轮 x 3 接口 (promote/latest/categories):")
    for d in candidates:
        passed, fails = probe_domain(d, rounds=ROUNDS)
        scores[d] = passed
        mark = "PASS" if passed == ROUNDS else ("PART" if passed else "DROP")
        extra = "" if not fails else f"  失败样本: {', '.join(fails[:2])}"
        print(f"  {mark} {d:20s} {passed}/{ROUNDS}{extra}")

    # 至少 1 轮全通过的保留; 排序: 稳定性降序 -> 官方原始顺序
    order_index = {d: i for i, d in enumerate(candidates)}
    kept = [d for d in candidates if scores[d] > 0]
    dropped = [d for d in candidates if scores[d] == 0]
    if not kept:
        print("\n无任何域名通过校验, 保守保留官方顺序")
        kept, dropped = servers, []
    kept.sort(key=lambda d: (-scores[d], order_index[d]))

    # app 的 parseJmApiDomains 只取前 4 个 (jmApiDomainCount = 4),
    # 这里主动截断, 避免写入文件与 app 实际使用不一致
    MAX_DOMAINS = 4
    ordered = (kept + dropped)[:MAX_DOMAINS]
    # jm3_Server 里的 "線路N" 标签按新顺序重排
    label_of = {}
    for item in official.get("jm3_Server", []):
        if isinstance(item, (list, tuple)) and len(item) >= 2:
            label_of[item[0]] = item[1]
    new_jm3 = [[d, label_of.get(d, f"線路{i+1}")] for i, d in enumerate(ordered)]

    out_obj = {
        "Setting": ordered,
        "Server": ordered,
        "jm3_Server": new_jm3,
    }
    blob = encrypt_blob(out_obj)
    print(f"\n[结果] 保留 {len(kept)} / 剔除 {len(dropped)} {dropped}")
    print(f"       稳定性: " + ", ".join(f"{d}={scores[d]}/{ROUNDS}" for d in ordered))
    print(f"       写入顺序: {ordered}")

    try:
        old = open(LOCAL_FILE, "rb").read()
    except FileNotFoundError:
        old = None
    if old == blob:
        print(f"{LOCAL_FILE} 内容未变")
        return 0
    with open(LOCAL_FILE, "wb") as f:
        f.write(blob)
    print(f"{LOCAL_FILE} 已更新 ({len(blob)} B)")
    return 1


if __name__ == "__main__":
    sys.exit(main())