# PicaComic 禁漫 (JM) / e-hentai API 校验、更新与排错手册

> 基线: PicaComic 4.2.11 (Pacalini fork) · 维护仓库: [yuu1020/PicaComic](https://github.com/yuu1020/PicaComic)
> 最近更新: 2026-12-04 (v3: 修复实机禁漫报错 + exhentai 权限排错)

## 一、已做的更新

### 1. API 校验 (完全复刻 APK 内置请求链路)

| 校验项 | 方法 | 结果 |
|---|---|---|
| 域名分发服务器 ×3 | GET `newsvr-2025.txt` → AES-256-ECB 解密 | ✅ 200, 密钥有效 |
| API 分流域名 | `POST /login` body=`&`, 401=存活 | ✅ 全部存活 |
| 官方最新域名 | 解密 `Server` 字段 | `cdnutc.club / cdnutc.cc / cdngwc.net / cdngwc.club` (+`cdnutc.me`) |
| 数据链路 | `GET /latest` `/categories` → `data` AES 解密 | ✅ 200 + 解密成功 |
| app 版本号 | `GET /static/jmapp3apk/version.json` | 官方 2.1.14 (原内置 2.1.12) |
| 图片 CDN | HEAD 各 `jmapiproxy` / `jmdanjonproxy` | ✅ 全在线, 官方 img_host = `cdn-msp.jmdanjonproxy.vip` |

工具: `jm_api_check.py` → 产出 `jm_api_check_report.json`。

### 2. 源码更新 (重新 `flutter build apk` 生效)

| 文件 | 变更 |
|---|---|
| `lib/network/jm_network/jm_network.dart` | `builtInApiDomains` 对齐官方并精选可用域名; `builtInImgUrls` 前置 `jmdanjonproxy.vip` |
| `lib/base.dart` | settings[86] 图片基础 URL; settings[89] jm 版本 → 2.1.14 |
| `lib/network/update.dart` | 检查更新 API / 下载页 → `yuu1020/PicaComic` |
| `lib/network/eh_network/eh_main_network.dart` | 新增 `refreshIgneous()`, 过滤 `igneous=mystery`, 空 body 精确诊断 |
| `lib/pages/ehentai/eh_login_page.dart` | igneous 标注由"非必要"改为"必填" |

### 3. APK 二进制 patch (无 Flutter 工具链时的路径)

`patch_apk.py` + `patch_apk_sign.ps1`，全部**等长替换**（Dart snapshot 为 `[长度前缀][内容]`，变长会破坏结构）：

| 目标 | 替换 |
|---|---|
| jm app 版本 | `2.1.12` → `2.1.14` (6=6) |
| 检查更新 API | `api.github.com/repos/Pacalini/...` → `.../yuu1020/...#` (尾 `#` 补 1 字符) |
| 更新下载页 | `github.com/Pacalini/PicaComic/releases/latest` → `.../yuu1020/...#` |
| 域名分发 ×3 | `rup4a04-c0{1,2,3}...bytepluses.com/newsvr-2025.txt` → 本仓库 raw 镜像 (`#mx`/`#mxxxx`/`#mxxx` 填充) |
| 内置域名 1 | `www.cdnhjk.net` (14) → `www.cdngwc.net` (14) |
| 内置域名 2 | `www.cdnutc.cc` (13) → `www.cdnutc.me` (13) |

流程: `python patch_apk.py` → `pwsh .\patch_apk_sign.ps1` (zipalign + apksigner v2/v3)。

### 4. 仓库自动化

- `newsvr-2025.txt`: 官方域名密文镜像（451B，BOM + base64 + AES）
- `sync_domains.py`: 从 3 个官方源同步该文件（可解密校验后才落盘）
- `.github/workflows/sync-jm-domains.yml`: 每日 UTC 3:17 自动同步，有变更即提交

### 4. 版本推进 (实现增量覆盖更新)

PicaComic 有**两套独立版本号**，必须同步推进，否则 app 自检与 Android 安装器认知不一致：

| 版本 | 位置 | 作用 | 值 |
|---|---|---|---|
| appVersion (常量) | `lib/foundation/def.dart` → 编译进 `libapp.so` | `checkUpdate()` 拿它与 GitHub release tag 比较 | 4.2.12 |
| versionName | `pubspec.yaml` `version:` + AndroidManifest | 显示、`aapt2 badging` | 4.2.12 |
| versionCode | `pubspec.yaml` 的 `+4212` + AndroidManifest | **Android 覆盖安装的判据** | 4212 |

**增量更新成立的三个条件**（缺一就要卸载重装）：
1. 包名不变：`com.github.pacalini.pica_comic`
2. 签名一致：始终用 `jm-update.keystore`（SHA-256 `c4bc1ded…771a28`）
3. `versionCode` 递增：4211 → 4212

满足后，旧版用户直接安装新版即为覆盖升级，**本地数据（收藏/设置/登录态）保留**，无需 WebDAV 迁移。

**AXML 改动方式**（`patch_apk.py`）：
- `versionName`：AndroidManifest string pool 内的 UTF-16LE 字面量，`4.2.11`→`4.2.12` 等长替换
- `versionCode`：解析 AXML chunk，按资源 ID `0x0101021b` 定位 attribute，把 typedValue.data 改 int32（不能靠字节搜，会误伤）
- `appVersion`：`libapp.so` 内 2 处 `4.2.11` → `4.2.12`

**发布下一版的标准步骤**：
1. 改 `pubspec.yaml`（`4.2.12+4212` → `4.2.13+4213`）、`lib/foundation/def.dart`（`appVersion`）
2. 改 `patch_apk.py` 顶部 `APP_OLD/APP_NEW/VER_CODE_OLD/VER_CODE_NEW` 与 `APKS` 输出名
3. `python patch_apk.py` → `pwsh .\patch_apk_sign.ps1`
4. `aapt2 dump badging` 复核 versionCode/versionName
5. 改 `update_release.ps1` 的 `$tag`（`v4.2.13`）与 APK 文件名 → 运行，创建新 Release

`verify_update_flow.py` 可复刻 `checkUpdate()/compareSemVer()` 逻辑，模拟不同已装版本的检查结果。

## 二、实机故障排查

### 现象 1: 禁漫页报 `Invalid response from JM API. The API domain may expired; please update the API domains in settings.`

**真正的根因（第二次反复后确认）**

app 启动时会从 `domainUrls` 拉取域名列表，**并覆盖内置列表**。此前 `newsvr-2025.txt` 照抄了官方顺序：

```
官方顺序: cdnutc.club, cdnutc.cc, cdngwc.net, cdngwc.club
             ↑ index=0，实测 0/3 可用（/promote 主页接口间歇 500）
```

于是 `settings[17]=0` 必然落到 `cdnutc.club` → 主页（`/promote`）与最新页（`/latest`）报错。内置域名改得再好也没用，因为**运行时会被镜像文件覆盖**。

**最终修复**：`sync_domains.py` 不再照抄官方顺序，改为

1. 对每个候选域名实测 app 真正调用的三个接口（`promote` / `latest` / `categories`），**各 3 轮**
2. 每轮都要求 200 + `data` 完成 AES 解密，以通过轮数作为稳定性得分
3. 剔除 0 分域名，按得分降序重排，再用官方密钥重新加密写回
4. 截断为 4 项（对齐 app 的 `jmApiDomainCount = 4`）

实测稳定性（同一时间窗）：

| 域名 | 得分 | 备注 |
|---|---|---|
| www.cdngwc.net | **3/3** | |
| www.cdngwc.club | **3/3** | |
| www.cdnutc.cc | 2/3 | /promote 间歇失败 |
| www.cdnutc.me | 1/3 | |
| www.cdnutc.club | **0/3** | 剔除（官方 index=0） |

新镜像顺序 → `cdngwc.net, cdngwc.club, cdnutc.cc, cdnutc.me`，`index=0` 直达 3/3 域名。
同时 `indexOf(旧域名) == -1` 会让 app 把 index 重置为 0，用户无需手动切分流。

**早期误判记录（供复盘）**：
- 第一次以为只是 `cdnhjk.net` 退役 → 改了内置域名，无效
- 第二次以为 `/categories` 500 是问题 → 其实 `/promote` 才是主页
- 教训：**单次探测 + 只看一个接口，会把间歇性故障当成"域名死/域名活"**

**用户侧兜底**：设置 → 禁漫天堂 → 「更新API域名」强制刷新一次；或切换分流。

### 现象 2: e-hentai 选 `exhentai.org` 报 `Empty Data. No permission to access this page. Please check your account and cookie.`

**根因（实测确认）**：exhentai 对无效会话返回 **HTTP 200 + 0 字节 body**，并下发 `Set-Cookie: igneous=mystery` 表示无权限。

| 请求条件 | 响应 |
|---|---|
| 无任何 cookie | `302`, 0 B |
| 仅 `nw=1` | `302`, 0 B |
| `ipb_member_id` + `ipb_pass_hash`，无 `igneous` | `200`, 0 B + `igneous=mystery` |
| 伪造 `igneous=abcdefg` | `200`, 0 B + `igneous=mystery` |
| `e-hentai.org` 首页（对照） | `200`, 54907 B 正常 HTML |

`igneous` 自 2021 起是 exhentai **强制校验**项，并非"非必要"。

**源码修复**：`refreshIgneous()` 用 `ipb_member_id`+`ipb_pass_hash` 请求 `https://e-hentai.org/`，从 `Set-Cookie` 取回真实 `igneous` 并写入 `.e-hentai.org` / `.exhentai.org`；`getCookies()` 过滤 `mystery`；空 body 时区分"缺 igneous"与"账号无权限"。

> ⚠ 该修复需重新构建 APK 才生效。二进制 patch 改不了这段 Dart 逻辑，**当前 APK 仍需手动填 igneous**。

**用户侧正确做法**：
1. 浏览器登录 `e-hentai.org`（账号需能正常打开 `exhentai.org`）
2. F12 → Application → Cookies → `exhentai.org` → 复制 `ipb_member_id`、`ipb_pass_hash`、`igneous`
3. PicaComic → 设置 → e-hentai 账号 → 三项全部填入（igneous 必填）
4. 先用 `e-hentai.org` 选项验证账号可用，再切 `exhentai.org`
5. 仍然空 body ⇒ 该账号无 exhentai 权限（新账号/地区受限），与客户端无关

## 三、注意事项

### 禁漫 API 机制

1. **域名三级兜底**：运行时失效自动 `refreshApiDomains()` 并持久化 → 设置页「更新API域名」→ `builtInApiDomains` 内置列表（随版本发布，需定期校对）。
2. **分发服务器密文格式**：UTF-8 BOM + base64(AES-256-ECB)；key = `md5hex(API_DOMAIN_SERVER_SECRET)` 的 ASCII 32 字节；secret 为 **24 字符** `diosfjckwpqpdfjkvnqQjsik`（从 charCodes 转写极易多/漏字符，本次踩坑多写一个 `q` 导致整段乱码）；解密后 PKCS7 unpad 或按尾部 `}`/`]` 截断；取 `Server` 前 4 个。
3. **请求 token**：`token = md5hex("{ts}" + "18comicAPPContent")`，`tokenparam = "{ts},{jmAppVersion}"`。`/chapter_view_template` 必须用同一 secret，其余接口数据解密用 `185Hcomic3PAPP7R`，混用 403。
4. **数据解密**：key = `md5hex("{ts}185Hcomic3PAPP7R")` 的 ASCII 32 字节 → AES-256-**ECB**；`data` 为 base64；**ts 必须与 tokenparam 中的 ts 完全一致**。
5. **判活标准**：`POST /login` body=`&`，**401 = 域名活着**；HTML/空 body/500 = 失效或不稳。个别线路对 `/setting`、`/categories` 间歇 500，属服务端波动。
6. **已知服务端问题**：`/promote?page=0` 一律 500（与客户端无关），验证链路请用 `/latest` 或 `/categories`。

### APK 二进制 patch 约束

7. **只能等长替换**：Dart AOT snapshot 字符串为 `[长度前缀][内容]`（14→`0x9c`，13→`0x9a`，15→`0x9e`），变长会破坏整个 snapshot。
8. **so 必须保持 `STORED`**（compress=0），等长替换后 zip 布局不变。
9. **Python `zipfile` 重写会丢弃 APK Signing Block (v2/v3)**，还需手动剥 `META-INF/*.{SF,RSA,DSA,EC}` 与 `MANIFEST.MF`，再 `zipalign` + `apksigner`。
10. **重签即换证书**：设备上须卸载原版再装（数据用 app 内 WebDAV 迁移）；后续更新务必用同一 keystore。
11. **`jm-update.keystore` 不入库**（已 gitignore，`*.keystore` / `*.jks` 一并排除）。
    密码**不得写进脚本**：`patch_apk_sign.ps1` 从环境变量 `KS_PASS` 或本地
    `.keystore-pass.txt`（已 gitignore）读取。
    ⚠ 曾有一版脚本硬编码明文密码并进入公开仓库，已通过
    `keytool -storepasswd` 轮换该密码使其失效 —— 轮换只改 keystore 保护密码，
    私钥与证书不变，**签名结果与已发布 APK 完全一致**，用户无需重装。
12. **优先用 Flutter 重建**（`flutter build apk --release`），二进制 patch 仅应急。
13. **APK 内 `Pacalini` 剩余 3 处不可改**：`MethodChannel` 通道名（`com.github.pacalini.pica_comic/*`，平台原生端注册匹配）与关于页/字体 CDN 链接。

### 环境依赖（实测可用）

- Python 3.10 + `cryptography` + `requests`（无 pycryptodome 时用 cryptography 替代 AES-ECB）
- Android build-tools 36.0.0：`zipalign.exe` / `apksigner.bat`
- Java：Android Studio JBR（设 `JAVA_HOME` 后 apksigner 可用）
- Windows 坑：`powershell.exe` 子进程用 GBK 读 UTF-8 脚本会乱码中文路径 → 用 pwsh 当前会话执行；Python 输出加 `-X utf8`

### 参考实现

- [hect0x7/JMComic-Crawler-Python](https://github.com/hect0x7/JMComic-Crawler-Python) — `jm_config.py` / `jm_client_impl.py` / `jm_toolkit.py`，跟进禁漫密钥与域名变更的首选参照
- [LovelyFlash/JMComic-HarmonyOS](https://github.com/LovelyFlash/JMComic-HarmonyOS) — 域名密文 "ts 传空串 + 去 BOM" 旁证
- [Pacalini/PicaComic](https://github.com/Pacalini/PicaComic) — 本仓库上游

## 四、文件索引

> 流程速查与 24 条踩坑记录见 [WORKFLOW_AND_PITFALLS.md](WORKFLOW_AND_PITFALLS.md)。

| 文件 | 作用 |
|---|---|
| `jm_api_check.py` | 完整校验（分发服务器/域名判活/版本/数据链路/CDN） |
| `jm_api_check_report.json` | 最近一次校验报告 |
| `sync_domains.py` | 官方 newsvr 密文同步（本地/Actions 共用） |
| `newsvr-2025.txt` | 域名分发密文镜像（app 域名更新数据源） |
| `.github/workflows/sync-jm-domains.yml` | 每日自动同步 |
| `patch_apk.py` | APK 等长替换（版本/更新寻址/域名分发/内置域名） |
| `patch_apk_sign.ps1` | zipalign + apksigner 重签 |
| `upload_github.ps1` | 建仓 + 推送 + 首版 Release |
| `update_release.ps1` | 替换 Release 资产 |
| `probe_exhentai.py` | exhentai cookie 行为探测 |
| `verify_update_flow.py` | 复刻 checkUpdate/compareSemVer 验证升级链路 |
| `jm-update.keystore` | 重签密钥（**仅本地**） |
| `build/apk/PicaComic-4.2.12-jm-updated*.apk` | 更新后 APK（v2+v3 已签名） |