# 流程要点与坑点清单

> 项目: PicaComic (Pacalini fork) 禁漫 / e-hentai 适配与 APK 重签发布
> 覆盖: 4.2.11 → 4.2.12 · 仓库: [yuu1020/PicaComic](https://github.com/yuu1020/PicaComic)
> 用途: 下次再碰同类任务时照着走; 每条坑都是这次真实踩到的

---

## 一、流程要点

### 1. API 校验 (先证伪再动手)

固定 6 步, 任何一步失败都不要往下改代码:

| # | 检查 | 判定标准 |
|---|---|---|
| 1 | 域名分发服务器 (3 个 URL) | HTTP 200 **且** 能 AES 解密出 `Server` 列表 |
| 2 | 每个 API 域名 `POST /login` (body=`&`) | **401 = 活着** (未登录), HTML/空 body = 死 |
| 3 | 每个域名的**数据接口** `GET /latest`、`/categories` | 200 + `data` 能 AES 解密 (仅 /login 401 不够!) |
| 4 | `GET /static/jmapp3apk/version.json` | 拿官方最新 app 版本号 |
| 5 | 图片 CDN HEAD 探测 | 200/301/403/404 都算服务器在线 |
| 6 | 记录结果到 json | 便于对比历史 |

一条命令: `python jm_api_check.py`。

### 2. 源码更新

改常量即可, 不需要动请求逻辑:

- `builtInApiDomains` — 只放**数据接口实测可用**的域名, 按稳定性排序
- `domainUrls` — 分发地址 (本仓库镜像 + jsDelivr + 官方兜底)
- `builtInImgUrls` / `settings[86]` — 图片 CDN
- `settings[89]` — jm app 版本号 (影响 `tokenparam`, 过旧可能被拒)
- `update.dart` — app 自更新地址
- `def.dart` `appVersion` — app 自检版本

### 3. APK 二进制 patch (无 Flutter 工具链时)

```
python patch_apk.py            # 等长替换 + 剥签名
pwsh .\patch_apk_sign.ps1      # zipalign + apksigner v2/v3
```

替换清单: 版本号 (app/jm) + AndroidManifest versionName/versionCode + 更新寻址 + 域名分发 + 内置域名。

### 4. 发版 (增量更新)

必须**同时**推进三个版本号, 并保持签名不变:

1. `pubspec.yaml`: `4.2.12+4212` → `4.2.13+4213`
2. `lib/foundation/def.dart`: `appVersion = "4.2.13"`
3. `patch_apk.py`: `APP_OLD/APP_NEW/VER_CODE_OLD/VER_CODE_NEW` + `APKS` 输出名
4. patch → sign → `aapt2 dump badging` 复核
5. `update_release.ps1`: 改 `$tag` 与 APK 文件名 → 建 Release

增量更新成立的条件 (缺一必须卸载重装):
包名不变 + 签名一致 + `versionCode` 递增。

### 5. 发布后验证

`python verify_update_flow.py` — 复刻 `checkUpdate()`/`compareSemVer()`, 模拟已装 4.2.11 / 4.2.12 / 4.2.13 三种情况的判定结果。

---

## 二、坑点清单

### A. 密码学 / 密文格式

#### 坑 1 `domainSecret` 从 charCodes 转写多一个字符 → 整段乱码

**现象**: 3 个分发服务器全部 HTTP 200, 但 AES 解密出来是乱码 `%wSOͱ`, 报 `UnicodeEncodeError` / 解码失败。
**根因**: Dart 源码里是 `[100,105,111,115,...,105,107]` 的 charCodes 数组, 人工转成字符串时多写了一个 `q`, 变成 25 字符; 密钥错了但**不报错**, 只是解出噪声。正确值是 24 字符 `diosfjckwpqpdfjkvnqQjsik`。
**解法**: 加 `assert len(secret) == 24`; 用官方参考实现 (jmcomic `jm_config.py`) 交叉核对。

#### 坑 2 密文带 UTF-8 BOM, 直接 base64 解码失败

**现象**: `binascii.Error` 或解出空; 文件头是 `ef bb bf`。
**根因**: `newsvr-2025.txt` 内容是 `BOM + base64(AES 密文)`。
**解法**: 解码前剥掉所有开头非 ASCII 字节:
```python
while text and not text[0].isascii():
    text = text[1:]
```

#### 坑 3 两种截断方式不等价

- PicaComic (`convertData`): 解密后从尾部找最后一个 `}` 或 `]` 截断
- jmcomic (`decode_resp_data`): 按 PKCS7 `data[:-data[-1]]` 去 padding

两者对同一份数据通常结果一致, 但**校验脚本里要固定用一种并保持一致**, 否则会出现"app 能解、脚本报错"的假故障。

#### 坑 4 `ts` 必须与 `tokenparam` 里的完全一致

**现象**: token 校验通过 (200), 但 `data` 解密乱码。
**根因**: 数据密钥是 `md5hex("{ts}185Hcomic3PAPP7R")`, 用的是**请求时**的 ts; 若解密时重新取了一次时间戳, 密钥就错了。
**解法**: 请求与解密复用同一个 ts 变量。

#### 坑 5 `/chapter_view_template` 用不同密钥

普通接口数据密钥 `185Hcomic3PAPP7R`; 但该接口的 token 必须用 `18comicAPPContent`, 混用 403。PicaComic 里这两处本就是分开的, 改动时不要"统一"掉。

### B. 域名判活

#### 坑 6 只测 `/login` 会误判 — 本次事故的直接原因

**现象**: `www.cdnhjk.net` 的 `POST /login` 返回 **401 (看起来活着)**, 但手机装 APK 后禁漫页报
`Invalid response from JM API. The API domain may expired`。
**根因**: 该域名已从官方 `Server` 列表**退役**。服务端残余路由对 `/login` 仍回 401, 对数据接口返回 HTML/500。app 拿到 HTML → `decodeJmApiResponse` 判非 JSON → 抛异常。
**教训**: **判活必须测真正的数据接口** (`/promote` + `/latest` + `/categories`) 并完成 AES 解密; `/login` 401 只能证明"有进程在听"。

#### 坑 6b 只测一轮会把间歇性故障当成稳定结论 — 反复了两次

**现象**: 我两次"修好"域名, 用户手机上主页/最新依旧报错。
**根因链**:
1. app **启动时会用镜像文件覆盖内置域名列表**, 所以改 `builtInApiDomains` 本身无效
2. 镜像文件当时照抄官方顺序, 官方 `index=0` 是 `www.cdnutc.club`
3. 该域名的 `/promote`(主页接口) 是**间歇性** 500: 单轮探测有时 PASS 有时 DROP

**实测 (3 轮 x 3 接口)**:

| 域名 | 得分 |
|---|---|
| www.cdngwc.net | 3/3 |
| www.cdngwc.club | 3/3 |
| www.cdnutc.cc | 2/3 |
| www.cdnutc.me | 1/3 |
| www.cdnutc.club | **0/3** (官方 index=0, 正是报错源) |

**解法**:
- 镜像文件不再照抄官方顺序, 改为**实测打分 + 剔除 + 重排 + 重新加密写回**
- 每域名探测 **3 轮**, 全部接口每轮都要 200 + 解密成功才算通过
- 触发 app 侧生效的巧门: 新列表里**不含**旧域名 → `indexOf()` 返回 -1 → app 自动把 index 重置为 0
**教训**: 探测必须**多轮 + 覆盖 app 真正调用的接口**; 而且要先搞清楚"运行时谁在覆盖谁"。

#### 坑 7 服务端接口本身不稳, 别把 500 当域名死

实测 (同一天):

| 域名 | `/latest` | `/categories` |
|---|---|---|
| www.cdngwc.net | 200 | 200 |
| www.cdngwc.club | 200 | 200 |
| www.cdnutc.me | 200 | 200 |
| www.cdnutc.club | 200 | **500** |
| www.cdnutc.cc | 200 | **500** |
| www.cdnhjk.net | 200 | 200 |

`/promote?page=0` 则**全域名 500** (服务端问题, 与客户端无关)。

**解法**: 内置域名只放双接口都 200 的; `cdnutc.club/cc` 后置; 校验链路用 `/latest`/`/categories`, 不要用 `/promote` 判定。

#### 坑 8 等长限制导致内置域名重复

APK 里 `www.cdnhjk.net`(14) 只能换成同为 14 字符的 `www.cdngwc.net`, 于是列表变成
`[cdngwc.net, cdnutc.me, cdngwc.net, cdngwc.club]` —— 第 1、3 项重复。
**这是等长约束下的正常妥协**: 功能无影响, 但源码侧 (`builtInApiDomains`) 已改成不重复的 4 个, 两侧不完全一致需知悉。

#### 坑 9 把"寻址改到本仓库"当成稳定性提升

GitHub raw 在国内常被 DNS 污染/超时。`domainUrls` 首选镜像后, 若拉取失败会回退内置域名 —— 所以**内置域名必须可靠**, 镜像只是加分项。
**解法**: 源码里加 jsDelivr 镜像 `https://cdn.jsdelivr.net/gh/yuu1020/PicaComic@master/newsvr-2025.txt`。

### C. APK 二进制 patch

#### 坑 10 Dart snapshot 字符串**只能等长替换**

**现象(未遂)**: 想把域名换成更长的 `www.cdnutc.club` (15) 替换 `www.cdnhjk.net` (14)。
**根因**: `libapp.so` 里字符串是 `[长度前缀][内容]`, 14→`0x9c`、13→`0x9a`、15→`0x9e`。变长会让后续所有偏移错位, snapshot 直接损坏。
**解法**:
- 找等长候选 (`cdngwc.net` 14↔14, `cdnutc.me` 13↔13)
- 必须变长时用 **fragment 填充**: `yuu1020`(7) 比 `Pacalini`(8) 少 1 字符 → 尾部补 `#`, Dart `Uri.parse` 与浏览器都会剥离, 请求行为不变

#### 坑 11 so 必须保持 `STORED` (未压缩)

替换后字节数不变, zip 内偏移不变; 若被重新 deflate, 长度变化会导致 patch 失败或安装异常。`zipfile` 重写时要按 `info.compress_type` 原样写回。

#### 坑 12 重写 zip 会丢 v2/v3 签名, 但要手动剥 v1

`zipfile` 重写天然丢弃 APK Signing Block; 但 `META-INF/MANIFEST.MF`、`*.SF`、`*.RSA/.DSA/.EC` 是**普通文件**, 会残留并让安装器报签名冲突。必须显式过滤。

#### 坑 13 `versionCode` 不能用字节搜索定位

`4211` 的小端是 `73 10 00 00`, 文件里可能有其它整数撞上; 直接 replace 会改坏无关数据。
**解法**: 解析 AXML — 先读 ResourceMap, 再遍历 `START_ELEMENT` 的 attributes, 按资源 ID `0x0101021b` 定位, 把 typedValue.data 改成 int32(4212)。

#### 坑 14 `appVersion` 是编译期常量, 不是读 APK 元数据

`lib/foundation/def.dart` 里 `const appVersion = "4.2.11"` 会被编译进 `libapp.so`, `checkUpdate()` 用它做比较。只改 AndroidManifest 会出现: 系统认为是 4.2.12、app 自检仍认为 4.2.11 → 每次启动都提示更新。
**解法**: 两处都改 (so 内 2 处 + Manifest versionName/versionCode)。

#### 坑 15 `MethodChannel` 名里的 `Pacalini` **不能改**

`com.github.pacalini.pica_comic/*` 是 Dart 与 Android 原生端约定的通道名, 原生侧按同名字符串注册。改了就所有平台功能失效 (截图拦截/代理/音量键/鼠标)。APK 里残留的 3 处 `Pacalini` 属于此类 + 关于页链接, 不要动。

#### 坑 16 重签 = 换证书 = 老用户必须卸载

首次交付时没有交代清楚, 用户装完发现要卸载。之后的版本必须**始终用同一个 keystore** (`jm-update.keystore`), 并靠 `versionCode` 递增实现覆盖升级。keystore 绝不入库 (已 gitignore)。

#### 坑 16b 把签名密码硬编码进脚本 → 进了公开仓库

**现象**: `patch_apk_sign.ps1` 里写着 `-storepass <明文密码>`, 随首次提交进入公开仓库。
**危害边界**: 泄露的只是 keystore 的**保护密码**; 私钥文件从未入库, 所以无法凭密码伪造签名。但一旦 keystore 文件泄露, 密码已知等于直接可用。
**解法 (正确姿势)**:
1. 脚本改为从 `KS_PASS` 环境变量或本地 `.keystore-pass.txt` (gitignore) 读取
2. 用 `keytool -storepasswd` **轮换密码** —— 只改保护密码, **私钥与证书不变**, 签出的 APK 证书 SHA-256 与之前完全一致, 已发布用户无需重装
3. `.gitignore` 追加 `*.keystore` `*.jks` `*.bak` `.keystore-pass.txt` `.env*` `local.properties`
**教训**: 凭证轮换优先于历史重写 (历史重写会 force push, 破坏 tag/Release 关联)。凭证一旦换掉, 历史里的旧字符串就无利用价值了。

#### 坑 17 二进制 patch 改不了业务逻辑

Dart 编译产物只能改字符串常量。像 exhentai 的 `igneous` 处理这种逻辑缺陷, **只能改源码重新构建**, 二进制 patch 无能为力 —— 交付时要明确告知"这条修复需 flutter 重建才生效"。

### D. 工具链 / 环境

#### 坑 18 PowerShell 子进程用 GBK 读 UTF-8 脚本 → 中文路径乱码

**现象**: `& : The term 'D:\搴旂敤\AndroidS\jbr\bin\keytool.exe' is not recognized`。
**根因**: `powershell.exe -File xxx.ps1` 按系统 ANSI (GBK) 解码无 BOM 的 UTF-8 脚本, 路径里的 `应用` 变成乱码。
**解法**: 用 `pwsh` **当前会话**执行 (`& .\script.ps1`), 或给脚本加 BOM。

#### 坑 19 Python 控制台 GBK 输出 UnicodeEncodeError

**现象**: `UnicodeEncodeError: 'gbk' codec can't encode character '\u0371'`。
**解法**: `python -X utf8`; 脚本内 `sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")`。

#### 坑 20 内联 `-c` 脚本里 f-string 嵌引号 + 反斜杠 → SyntaxError

**现象**: `SyntaxError: unterminated string literal`。
**解法**: 超过几行的逻辑写成 `.py` 文件再跑, 别在 `python -c` 里堆 f-string 和转义。

#### 坑 21 `git credential fill` 在非交互模式下拿不到缓存

**现象**: `fatal: Cannot prompt because user interactivity has been disabled` / `No such device or address`。
**解法**: 首次授权时允许一次交互 (GCM 会弹浏览器), 之后同一会话内 `Invoke-RestMethod` 直接用 `git credential fill` 取到的 token; 或改用 `gh auth`。

#### 坑 21b Windows 上 `git filter-branch` 会假死

**现象**: 无论 `--tree-filter` 还是 `--index-filter`, 跑 10~20 分钟无输出, `refs/original` 始终为空, `git status` 显示 HEAD 未变; 进程有 `sh` 挂着。
**根因**: 该仓库树较大 (fonts/images 等) + Windows 文件系统与杀毒扫描, filter-branch 的逐 commit 处理极慢甚至卡住; 属环境问题而非命令错误。
**解法 (确定性替代)**: 直接重建为单一干净 commit:
```bash
git branch -f archive/legacy-master master   # 本地留档, 不推送
git checkout --orphan clean-master
git add -A && git commit -m "..."
git branch -D master && git branch -m master
git push --force origin master
```
代价是丢失远端历史; 但若目标是"彻底移除某个已失效的凭证", 这个方案最快且可控。
**顺序原则**: 先 `keytool -storepasswd` 轮换凭证, 再决定是否重写历史 —— 凭证一旦失效, 历史里的字符串就失去利用价值。

### E. e-hentai / exhentai

#### 坑 22 exhentai 用 `200 + 空 body` 表达"无权限"

实测矩阵:

| 请求条件 | 响应 |
|---|---|
| 无 cookie | `302`, 0 B |
| 仅 `nw=1` | `302`, 0 B |
| `ipb_member_id`+`ipb_pass_hash`, 无 `igneous` | `200`, **0 B** + `Set-Cookie: igneous=mystery` |
| 伪造 `igneous=abcdefg` | `200`, 0 B + `igneous=mystery` |
| `e-hentai.org` 首页 (对照) | `200`, 54907 B |

**要点**: 没有 4xx/5xx, 只能靠"body 为空"判断; 而 `igneous=mystery` 就是官方盖的"无权限"戳。绝不能把 `mystery` 当有效值存回 cookie jar。

#### 坑 23 `igneous` 不是"非必要"

旧版登录页文案写着 `igneous(非必要)`, 而 exhentai 自 2021 起强制校验。缺了它 100% 空 body。
**解法**: 文案改为"必填"; 源码新增 `refreshIgneous()` —— 用 member/pass cookie 请求 `https://e-hentai.org/`, 从 `Set-Cookie` 取回真实 igneous, 同时写入 `.e-hentai.org` 与 `.exhentai.org`。

#### 坑 24 账号本身没有 exhentai 权限时, 客户端无解

新注册/地区受限账号即使 cookie 全对也是空 body。必须先用 `e-hentai.org` 选项验证账号可用, 再切 `exhentai.org`, 否则会把账号问题误判成客户端 bug。

---

## 三、下次动手前的自检

- [ ] 域名判活测的是**数据接口**且完成了解密, 不是 `/login`
- [ ] 所有待替换字符串已核对**字节长度相等**
- [ ] `libapp.so` 保持 `STORED`, 签名文件已剥离
- [ ] `versionCode` 通过 AXML 资源 ID 定位修改, 不是字节搜索
- [ ] 三处版本号 (appVersion / versionName / versionCode) 同步推进
- [ ] 签名 keystore 与上一版一致, 且未入库
- [ ] 脚本用 `pwsh` 当前会话跑, Python 加 `-X utf8`
- [ ] 交付说明里写清: 哪些修复需 flutter 重建、哪些已进 APK