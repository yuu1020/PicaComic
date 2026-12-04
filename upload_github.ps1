# 上传 PicaComic 工作区到 GitHub (交互式凭证, 弹窗时请在浏览器完成授权)
$ErrorActionPreference = "Stop"

# 交互式 credential fill (GCM 弹窗; 用户完成授权后返回并缓存)
$raw = "protocol=https`nhost=github.com`n`n" | git credential fill 2>&1 | Out-String
$token = $null; $user = $null
foreach ($line in ($raw -split "`n")) {
  if ($line -match '^password=(.+)$') { $token = $Matches[1].Trim() }
  if ($line -match '^username=(.+)$') { $user = $Matches[1].Trim() }
}
if (-not $token) { Write-Host $raw; throw "未获取到 GitHub token" }
Write-Host "GitHub 用户: $user"

$repo = "PicaComic"
$api = "https://api.github.com"
$hdr = @{ Authorization = "Bearer $token"; "User-Agent" = "pica-upload" }

# 检查仓库是否已存在
$exists = $false
try {
  $r = Invoke-RestMethod -Uri "$api/repos/$user/$repo" -Headers $hdr -ErrorAction Stop
  $exists = $true
  Write-Host "仓库已存在: $($r.html_url)"
} catch {
  Write-Host "仓库不存在, 创建: $repo"
}
if (-not $exists) {
  $body = @{
    name = $repo
    description = "Pica Comic - Flutter comic app (Pacalini fork) with JM API validation & update tooling"
    private = $false
  } | ConvertTo-Json
  $r = Invoke-RestMethod -Method Post -Uri "$api/user/repos" -Headers $hdr -Body $body -ContentType "application/json"
  Write-Host "已创建: $($r.html_url)"
}

# remote: origin -> 自己仓库, upstream -> Pacalini 上游
git remote set-url origin "https://github.com/$user/$repo.git"
if (-not (git remote | Select-String -SimpleMatch "upstream")) {
  git remote add upstream "https://github.com/Pacalini/PicaComic.git"
}
git remote -v

# 推送 master (凭证已缓存时不再弹窗)
git push -u origin master 2>&1 | Select-Object -Last 5
if ($LASTEXITCODE -ne 0) { throw "push 失败" }
Write-Host ""
Write-Host "推送完成: https://github.com/$user/$repo" -ForegroundColor Green

# 上传 patched APK 到 Release (build/ 不入库, 用 Release assets 交付)
$tag = "v4.2.11-jm-updated"
try {
  $rel = Invoke-RestMethod -Uri "$api/repos/$user/$repo/releases/tags/$tag" -Headers $hdr -ErrorAction Stop
  Write-Host "Release 已存在: $($rel.html_url)"
} catch {
  $body = @{
    tag_name = $tag
    target_commitish = "master"
    name = "PicaComic 4.2.11 - JM API updated"
    body = "禁漫 API 校验与更新版`n`n- jm app version: 2.1.12 -> 2.1.14 (tokenparam)`n- builtInApiDomains: cdnhjk.net -> cdnutc.club (官方线路 1)`n- jm image base URL -> cdn-msp.jmdanjonproxy.vip`n- libapp.so 等长字节替换 + zipalign + apksigner v2/v3 重签`n`n签名密钥未随仓库分发, 详见 doc/JM_API_UPDATE_NOTES.md`n重签后需卸载原版安装 (WebDAV 迁移数据)."
    draft = $false
    prerelease = $false
  } | ConvertTo-Json
  $rel = Invoke-RestMethod -Method Post -Uri "$api/repos/$user/$repo/releases" -Headers $hdr -Body $body -ContentType "application/json"
  Write-Host "Release 已创建: $($rel.html_url)"
}

foreach ($apk in @("build\apk\PicaComic-4.2.11-jm-updated.apk",
                   "build\apk\PicaComic-4.2.11-jm-updated-arm64-v8a.apk",
                   "build\apk\PicaComic-4.2.11-jm-updated-x86_64.apk")) {
  $name = [IO.Path]::GetFileName($apk)
  $url = "https://uploads.github.com/repos/$user/$repo/releases/$($rel.id)/assets?name=$name"
  Invoke-RestMethod -Method Post -Uri $url -Headers $hdr -InFile $apk -ContentType "application/vnd.android.package-archive" | Out-Null
  Write-Host "  上传资产: $name ($([math]::Round((Get-Item $apk).Length/1MB,1)) MB)"
}
Write-Host "Release 资产上传完成: $($rel.html_url)" -ForegroundColor Green
