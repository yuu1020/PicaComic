# 清理旧 Release/tag, 发布 v4.2.13
$ErrorActionPreference = "Stop"
$raw = "protocol=https`nhost=github.com`n`n" | git credential fill 2>&1 | Out-String
$token = $null
foreach ($l in ($raw -split "`n")) { if ($l -match '^password=(.+)$') { $token = $Matches[1].Trim() } }
if (-not $token) { throw "未获取 token" }
$hdr = @{ Authorization = "Bearer $token"; "User-Agent" = "pica-release" }
$user = "yuu1020"; $repo = "PicaComic"

# 1. 删除旧 Release (tag 指向已被重写掉的 commit, 保留会悬空)
$rels = Invoke-RestMethod -Uri "https://api.github.com/repos/$user/$repo/releases" -Headers $hdr
foreach ($r in @($rels)) {
  if ($r.tag_name -ne "v4.2.13") {
    Invoke-RestMethod -Method Delete -Uri "https://api.github.com/repos/$user/$repo/releases/$($r.id)" -Headers $hdr | Out-Null
    Write-Host "删除旧 Release: $($r.tag_name)"
  }
}

# 2. 删除远端旧 tag
foreach ($t in @("v4.2.11-jm-updated", "v4.2.12")) {
  git push origin ":refs/tags/$t" 2>&1 | Out-Null
  Write-Host "删除远端 tag: $t"
}

# 3. 创建 v4.2.13 tag 并推送
git tag -f v4.2.13 2>&1 | Out-Null
git push --force origin refs/tags/v4.2.13 2>&1 | Select-Object -Last 1
Write-Host "已推送 tag v4.2.13"

# 4. 创建 Release
$body = @{
  tag_name = "v4.2.13"
  name = "PicaComic 4.2.13 - 禁漫主页/最新修复"
  body = @"
修复禁漫主页与禁漫最新页面持续报错 (Invalid response from JM API)。

**根因**
app 启动时会从本仓库的 `newsvr-2025.txt` 拉取域名列表并覆盖内置域名。
旧文件照抄了官方顺序，官方第一条 `www.cdnutc.club` 实测 **0/3** 通过
(`/promote` 主页接口间歇 500)，于是主页/最新必然报错。

**修复**
`sync_domains.py` 不再照抄官方顺序，而是对每个候选域名实测 app 真正调用的
三个接口 (`promote` / `latest` / `categories`) 各 3 轮并要求全部完成 AES 解密，
剔除死域名后按稳定性排序，再用官方密钥重新加密写回。

实测稳定性 (3 轮 x 3 接口):
| 域名 | 得分 |
|---|---|
| www.cdngwc.net | **3/3** |
| www.cdngwc.club | **3/3** |
| www.cdnutc.cc | 2/3 |
| www.cdnutc.me | 1/3 |
| www.cdnutc.club | 0/3 (剔除) |

新镜像顺序: cdngwc.net → cdngwc.club → cdnutc.cc → cdnutc.me
用户 index=0 落到 cdngwc.net，主页/最新正常。

**同时**
- 版本 4.2.12 → 4.2.13 (versionCode 4213)，可直接覆盖安装
- 仓库历史已重建为单一干净提交，清除早期误提交的签名密码
  (该密码此前已通过 keytool -storepasswd 轮换失效，私钥未泄露)
- 签名证书不变 (SHA-256 c4bc1ded…771a28)

安装后若仍报错，进 设置 → 禁漫天堂 → 点「更新API域名」强制刷新一次。
"@
  draft = $false
  prerelease = $false
} | ConvertTo-Json
$rel = Invoke-RestMethod -Method Post -Uri "https://api.github.com/repos/$user/$repo/releases" -Headers $hdr -Body $body -ContentType "application/json"
Write-Host "Release 已创建: $($rel.html_url)"

# 5. 上传资产
foreach ($apk in @("build\apk\PicaComic-4.2.13-jm-updated.apk",
                   "build\apk\PicaComic-4.2.13-jm-updated-arm64-v8a.apk",
                   "build\apk\PicaComic-4.2.13-jm-updated-x86_64.apk")) {
  $name = [IO.Path]::GetFileName($apk)
  $url = "https://uploads.github.com/repos/$user/$repo/releases/$($rel.id)/assets?name=$name"
  Invoke-RestMethod -Method Post -Uri $url -Headers $hdr -InFile $apk -ContentType "application/vnd.android.package-archive" | Out-Null
  Write-Host "  上传: $name ($([math]::Round((Get-Item $apk).Length/1MB,1)) MB)"
}

# 6. 最终校验
$r = Invoke-RestMethod -Uri "https://api.github.com/repos/$user/$repo/releases/tags/v4.2.13" -Headers $hdr
Write-Host "`n[验证] $($r.tag_name): $($r.assets.Count) 资产"
$r.assets | ForEach-Object { Write-Host "  $($_.name)  $([math]::Round($_.size/1MB,1))MB" }
$latest = Invoke-RestMethod -Uri "https://api.github.com/repos/$user/$repo/releases/latest" -Headers $hdr
Write-Host "app 检查更新将看到: $($latest.tag_name)"