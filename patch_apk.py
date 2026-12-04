# -*- coding: utf-8 -*-
"""
PicaComic APK patch (v4): 推进版本号 + 禁漫/更新寻址迁移

所有替换必须是**等长**的 (Dart AOT snapshot 字符串为 [长度前缀][内容],
AXML string pool 为 [长度][字符], 变长会破坏结构):

  版本推进 (实现增量覆盖更新, 无需卸载)
    - libapp.so   : "4.2.11" -> "4.2.12"  (appVersion 常量, 6=6)
    - AndroidManifest.xml : versionName UTF-16 "4.2.11"->"4.2.12"
    - AndroidManifest.xml : versionCode 4211 -> 4212 (int32, 结构解析定位)
    - libapp.so   : "2.1.12" -> "2.1.14"  (jm app version, 6=6)

  寻址迁移
    - 检查更新 API / 下载页 -> yuu1020/PicaComic
    - 域名分发 x3 -> 本仓库 raw 镜像
    - 内置 API 域名: cdnhjk.net->cdngwc.net, cdnutc.cc->cdnutc.me

  签名: 剥离 v1, zipfile 重写丢弃 v2/v3 -> 由 patch_apk_sign.ps1 重签
"""
import zipfile
import struct
import sys
import io
import os

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

APP_OLD, APP_NEW = b"4.2.11", b"4.2.13"
VER_CODE_OLD, VER_CODE_NEW = 4211, 4213

APKS = [
    ("build/apk/PicaComic-4.2.11.apk",
     "build/apk/PicaComic-4.2.13-jm-updated-unsigned.apk"),
    ("build/apk/PicaComic-4.2.11-arm64-v8a.apk",
     "build/apk/PicaComic-4.2.13-jm-updated-arm64-v8a-unsigned.apk"),
    ("build/apk/PicaComic-4.2.11-x86_64.apk",
     "build/apk/PicaComic-4.2.13-jm-updated-x86_64-unsigned.apk"),
]

JM_VER_OLD, JM_VER_NEW = b"2.1.12", b"2.1.14"

URL_MAP = [
    (b"https://api.github.com/repos/Pacalini/PicaComic/releases/latest",
     b"https://api.github.com/repos/yuu1020/PicaComic/releases/latest#"),
    (b"https://github.com/Pacalini/PicaComic/releases/latest",
     b"https://github.com/yuu1020/PicaComic/releases/latest#"),
    (b"https://rup4a04-c02.tos-cn-hongkong.bytepluses.com/newsvr-2025.txt",
     b"https://github.com/yuu1020/PicaComic/raw/master/newsvr-2025.txt#mx"),
    (b"https://rup4a04-c01.tos-ap-southeast-1.bytepluses.com/newsvr-2025.txt",
     b"https://github.com/yuu1020/PicaComic/raw/master/newsvr-2025.txt#mxxxx"),
    (b"https://rup4a04-c03.tos-cn-beijing.bytepluses.com.cn/newsvr-2025.txt",
     b"https://github.com/yuu1020/PicaComic/raw/master/newsvr-2025.txt#mxxx"),
]

DOMAIN_MAP = [
    # 14 -> 14: 已从官方 Server 列表退役, 手机侧 0/3 可用 -> 换 3/3 稳定的线路
    (b"www.cdnhjk.net", b"www.cdngwc.net"),
    # 注: www.cdnutc.cc (13) 实测 2/3, www.cdnutc.me (13) 1/3, 均不如
    # cdngwc.net/club, 故不再替换 slot2 (保持原样, 由镜像刷新覆盖)
]

for old, new in URL_MAP + DOMAIN_MAP + [(APP_OLD, APP_NEW), (JM_VER_OLD, JM_VER_NEW)]:
    assert len(old) == len(new), f"长度不等: {old} -> {new}"

# ---------------- AXML (binary AndroidManifest.xml) ----------------

RES_MAP = 0x0180
START_ELEMENT = 0x0102
TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_HEX = 0x11


def read_string_pool(buf, off, size):
    """返回 (strings, flags, strings_start)"""
    (_typ, hsz, _sz) = struct.unpack_from("<HHI", buf, off)
    string_count, style_count, flags, strings_start, styles_start = \
        struct.unpack_from("<IIIII", buf, off + 8)
    utf8 = (flags & 0x100) != 0
    strings = []
    offsets = struct.unpack_from("<%dI" % string_count, buf, off + 28)
    base = off + strings_start
    for o in offsets:
        p = base + o
        if utf8:
            # u8(charLen) [u8(byteLen) if charLen & 0x80]
            n = buf[p]
            if n & 0x80:
                n = ((n & 0x7F) << 8) | buf[p + 1]
                p += 2
            else:
                p += 1
            m = buf[p]
            if m & 0x80:
                m = ((m & 0x7F) << 8) | buf[p + 1]
                p += 2
            else:
                p += 1
            strings.append(buf[p:p + m].decode("utf-8", errors="replace"))
        else:
            n = struct.unpack_from("<H", buf, p)[0]
            p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", buf, p)[0]
                p += 2
            strings.append(buf[p:p + n * 2].decode("utf-16-le", errors="replace"))
    return strings, utf8, base


def patch_manifest(data):
    """推进 versionCode(int) 与 versionName(string), 返回 (新数据, 日志, 是否成功)"""
    buf = bytearray(data)
    logs = []
    ok = True

    # 1) versionName: string pool 内 UTF-16 字面量, 等长替换
    old_u16 = APP_OLD.decode().encode("utf-16-le")
    new_u16 = APP_NEW.decode().encode("utf-16-le")
    n = buf.count(old_u16)
    if n == 1:
        buf = bytearray(bytes(buf).replace(old_u16, new_u16))
        logs.append(f"versionName {APP_OLD.decode()}->{APP_NEW.decode()}")
    else:
        logs.append(f"versionName: {n} occurrences (skip!)")
        ok = False

    # 2) 收集 ResourceMap: attr 名索引 -> 资源 id
    res_map = None
    off = 8
    while off + 8 <= len(buf):
        ctyp, chsz, csize = struct.unpack_from("<HHI", buf, off)
        if csize < 8 or off + csize > len(buf):
            break
        if ctyp == RES_MAP:
            cnt = (csize - chsz) // 4
            res_map = list(struct.unpack_from("<%dI" % cnt, buf, off + chsz))
        off += csize

    # 3) 定位 versionCode 属性 (res id 0x0101021b)
    off = 8
    found = False
    while off + 8 <= len(buf):
        ctyp, chsz, csize = struct.unpack_from("<HHI", buf, off)
        if csize < 8 or off + csize > len(buf):
            break
        if ctyp == START_ELEMENT:
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", buf, off + 24)
            for i in range(attr_count):
                a = off + 16 + attr_start + i * attr_size
                a_ns, a_name, a_raw = struct.unpack_from("<III", buf, a)
                t_size, t_res0, t_type, t_data = struct.unpack_from("<HBBI", buf, a + 12)
                res_id = res_map[a_name] if res_map and a_name < len(res_map) else None
                if res_id != 0x0101021b and t_data != VER_CODE_OLD:
                    continue
                if t_type not in (TYPE_INT_DEC, TYPE_INT_HEX):
                    continue
                struct.pack_into("<I", buf, a + 16, VER_CODE_NEW)
                logs.append(
                    f"versionCode {t_data}->{VER_CODE_NEW} (res=0x{res_id:08x})"
                    if res_id else f"versionCode {t_data}->{VER_CODE_NEW}")
                found = True
                break
            if found:
                break
        off += csize
    if not found:
        logs.append("versionCode: not found (skip!)")
        ok = False
    return bytes(buf), logs, ok


def is_signature_file(name):
    base = name.rsplit("/", 1)[-1].lower()
    if not name.startswith("META-INF/"):
        return False
    return base == "manifest.mf" or base.endswith((".sf", ".rsa", ".dsa", ".ec"))


def patch_so(data):
    logs, ok = [], True
    for old, new, label in [
        (APP_OLD, APP_NEW, "appVersion"),
        (JM_VER_OLD, JM_VER_NEW, "jm version"),
    ]:
        n = data.count(old)
        if n >= 1:
            data = data.replace(old, new)
            logs.append(f"{label} {old.decode()}->{new.decode()} x{n}")
        else:
            logs.append(f"{label}: not found (skip!)")
            ok = False
    for old, new in URL_MAP:
        n = data.count(old)
        if n == 1:
            data = data.replace(old, new)
            logs.append(f"url {old.decode().split('/')[2]} -> repo")
        elif n == 0:
            logs.append(f"url {old.decode().split('/')[2]}: absent")
        else:
            logs.append(f"url {old.decode().split('/')[2]}: {n} occurrences (skip!)")
            ok = False
    for old, new in DOMAIN_MAP:
        n = data.count(old)
        if n == 1:
            data = data.replace(old, new)
            logs.append(f"domain {old.decode()}->{new.decode()}")
        elif n == 0:
            logs.append(f"domain {old.decode()}: absent")
        else:
            logs.append(f"domain {old.decode()}: {n} occurrences (skip!)")
            ok = False
    return data, logs, ok


def patch(src, dst):
    zin = zipfile.ZipFile(src, "r")
    if os.path.exists(dst):
        os.remove(dst)
    zout = zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9)
    all_ok, patched_so, patched_mf = True, 0, False
    for info in zin.infolist():
        if is_signature_file(info.filename):
            continue
        data = zin.read(info.filename)

        if info.filename.endswith("libapp.so"):
            data, logs, ok = patch_so(data)
            all_ok = all_ok and ok
            patched_so += 1
            print(f"  [so] {info.filename.split('/')[1]}: {'; '.join(logs)}")
        elif info.filename == "AndroidManifest.xml":
            data, logs, ok = patch_manifest(data)
            all_ok = all_ok and ok
            patched_mf = True
            print(f"  [manifest] {'; '.join(logs)}")

        if info.compress_type == zipfile.ZIP_STORED:
            zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
            zi.external_attr = info.external_attr
            zout.writestr(zi, data, compress_type=zipfile.ZIP_STORED)
        else:
            zout.writestr(info.filename, data, compress_type=zipfile.ZIP_DEFLATED,
                          compresslevel=9)
    zout.close()
    zin.close()
    print(f"  => {dst} ({os.path.getsize(dst):,}B) so={patched_so} "
          f"manifest={'ok' if patched_mf else 'MISSING'} "
          f"result={'OK' if all_ok else 'FAIL'}")
    return all_ok and patched_mf


ok = True
for src, dst in APKS:
    print(f"== {src} ==")
    ok = patch(src, dst) and ok

print("\n结果:", "全部成功" if ok else "存在未替换项")
sys.exit(0 if ok else 1)