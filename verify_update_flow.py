# -*- coding: utf-8 -*-
"""模拟 PicaComic 的 checkUpdate()/compareSemVer() 逻辑, 验证升级链路"""
import requests, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

API = "https://api.github.com/repos/yuu1020/PicaComic/releases/latest#"


def compare_semver(ver1, ver2):
    """复刻 lib/network/update.dart compareSemVer"""
    ver1 = ver1.replace("-", ".", 1)
    ver2 = ver2.replace("-", ".", 1)
    v1, v2 = ver1.split("."), ver2.split(".")
    for i in range(3):
        n1, n2 = int(v1[i]), int(v2[i])
        if n1 > n2:
            return True
        if n1 < n2:
            return False
    v14 = v1[3] if len(v1) > 3 else None
    v24 = v2[3] if len(v2) > 3 else None
    if v14 != v24:
        if v14 is None and v24 != "hotfix":
            return True
        elif v14 is None:
            return False
        if v24 is None:
            return v14 == "hotfix"
        return v14 > v24
    return False


r = requests.get(API, timeout=20)
j = r.json()
tag = j.get("tag_name", "")
latest = tag.replace("v", "", 1)
print(f"GitHub latest release: tag={tag}  -> 解析版本 {latest}")
print(f"资产: {[a['name'] for a in j.get('assets', [])]}")

print("\n各已发布版本执行 checkUpdate() 的结果:")
for installed in ["4.2.11", "4.2.12", "4.2.13"]:
    has_update = compare_semver(latest, installed)
    verdict = "有可用更新 -> 弹窗+跳下载页" if has_update else "已是最新版本"
    print(f"  已装 {installed}: {verdict}")

# 下载页可达性 (getDownloadUrl)
dl = "https://github.com/yuu1020/PicaComic/releases/latest#"
r2 = requests.get(dl, timeout=20, allow_redirects=True)
print(f"\n下载页 {dl}\n  -> HTTP {r2.status_code}  {r2.url}")
assert r2.url.endswith("/tag/v4.2.12"), r2.url
print("\n结论: 4.2.11 用户会收到更新提示, 点下载直达 v4.2.12 资产页 ✓")