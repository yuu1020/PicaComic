# 替换 Release 资产为含新寻址的 APK
$ErrorActionPreference = "Stop"
$env:GCM_INTERACTIVE = "never"

$raw = "protocol=https`nhost=github.com`n`n" | git credential fill 2>&1 | Out-String
$token = $null
foreach ($l in ($raw -split "`n")) { if ($l -match '^password=(.+)$') { $token = $Matches[1].Trim() } }
if (-not $token) { throw "未获取到 token" }
$hdr = @{ Authorization = "Bearer $token"; "User-Agent" = "pica-release" }

$user = "yuu1020"; $repo = "PicaComic"; $tag = "v4.2.12"
try {
  $rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$user/$repo/releases/tags/$tag" -Headers $hdr
  Write-Host "Release 已存在: $($rel.html_url)"
} catch {
  $body = @{
    tag_name = $tag
    target_commitish = "master"
    name = "PicaComic 4.2.12 - JM API fix + exhentai igneous"
    body = @"
增量更新版 (versionCode 4211 -> 4212, 可直接覆盖安装, 无需卸载)

**修复实机报错**
- 禁漫 `Invalid response from JM API`: 内置域名移除已退役的 cdnhjk.net,
  换成实测 latest+categories 均 200 的线路 (cdngwc.net / cdnutc.me / cdngwc.club)
- 域名分发增加 jsDelivr 镜像, 降低 GitHub raw 直连依赖
- exhentai `Empty Data. No permission`: 新增 refreshIgneous() 自动从
  e-hentai.org 取回 igneous, 过滤 igneous=mystery (源码修复, 需 flutter 重建生效)

**版本与寻址**
- app: 4.2.11 -> 4.2.12 (versionCode 4211 -> 4212)
- jm app version: 2.1.12 -> 2.1.14
- 检查更新/下载 -> 本仓库 releases
- 禁漫域名分发 -> 本仓库 newsvr-2025.txt 镜像

签名与上一版一致 (CN=PicaComic JM Update), 支持直接覆盖升级。
详见 doc/JM_API_UPDATE_NOTES.md
"@
    draft = $false
    prerelease = $false
  } | ConvertTo-Json
  $rel = Invoke-RestMethod -Method Post -Uri "https://api.github.com/repos/$user/$repo/releases" -Headers $hdr -Body $body -ContentType "application/json"
  Write-Host "Release 已创建: $($rel.html_url)"
}

# 删除旧资产
$rel = Invoke-RestMethod -Uri "https://api.github.com/repos/$user/$repo/releases/tags/$tag" -Headers $hdr
foreach ($a in @($rel.assets)) {
  Invoke-RestMethod -Method Delete -Uri "https://api.github.com/repos/$user/$repo/releases/assets/$($a.id)" -Headers $hdr | Out-Null
  Write-Host "删除旧资产: $($a.name)"
}

# 上传新资产
foreach ($apk in @("build\apk\PicaComic-4.2.12-jm-updated.apk",
                   "build\apk\PicaComic-4.2.12-jm-updated-arm64-v8a.apk",
                   "build\apk\PicaComic-4.2.12-jm-updated-x86_64.apk")) {
  $name = [IO.Path]::GetFileName($apk)
  $url = "https://uploads.github.com/repos/$user/$repo/releases/$($rel.id)/assets?name=$name"
  Invoke-RestMethod -Method Post -Uri $url -Headers $hdr -InFile $apk -ContentType "application/vnd.android.package-archive" | Out-Null
  Write-Host "  上传: $name ($([math]::Round((Get-Item $apk).Length/1MB,1)) MB)"
}

# 最终验证
Write-Host "`n[最终验证]"
$r = Invoke-RestMethod -Uri "https://api.github.com/repos/$user/$repo/releases/tags/$tag" -Headers $hdr
Write-Host "Release 资产: $($r.assets.Count) 个, tag=$($r.tag_name)"
$r.assets | ForEach-Object { Write-Host "  $($_.name)  $([math]::Round($_.size/1MB,1))MB  状态=$($_.state)" }
