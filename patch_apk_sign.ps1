# PicaComic APK zipalign + 重签
#
# 密码来源 (按优先级):
#   1. 环境变量 KS_PASS
#   2. 同目录 .keystore-pass.txt (已在 .gitignore, 不入库)
# 明文密码不得写进脚本或提交到仓库.
$ErrorActionPreference = "Stop"

$bt   = "$env:LOCALAPPDATA\Android\Sdk\build-tools\36.0.0"
$java = "D:\应用\AndroidS\jbr"
$env:JAVA_HOME = $java
$env:PATH = "$java\bin;$bt;$env:PATH"

$ks = ".\jm-update.keystore"
$ksPass = $env:KS_PASS
if (-not $ksPass -and (Test-Path ".\.keystore-pass.txt")) {
  $ksPass = (Get-Content ".\.keystore-pass.txt" -Raw).Trim()
}
if (-not $ksPass) {
  throw "缺少 keystore 密码: 请设置环境变量 KS_PASS, 或创建 .keystore-pass.txt (勿入库)"
}

if (-not (Test-Path $ks)) {
  throw "缺少 $ks (仅本地持有, .gitignore 已排除)"
}

$jobs = @(
  @{ in = "build\apk\PicaComic-4.2.13-jm-updated-unsigned.apk";
     out = "build\apk\PicaComic-4.2.13-jm-updated.apk" },
  @{ in = "build\apk\PicaComic-4.2.13-jm-updated-arm64-v8a-unsigned.apk";
     out = "build\apk\PicaComic-4.2.13-jm-updated-arm64-v8a.apk" },
  @{ in = "build\apk\PicaComic-4.2.13-jm-updated-x86_64-unsigned.apk";
     out = "build\apk\PicaComic-4.2.13-jm-updated-x86_64.apk" }
)

foreach ($j in $jobs) {
  $aligned = "$($j.in).aligned"
  Write-Host "`n[1] zipalign: $($j.in)"
  & "$bt\zipalign.exe" -f -p 4 $j.in $aligned
  if ($LASTEXITCODE -ne 0) { throw "zipalign failed: $($j.in)" }

  Write-Host "[2] apksigner sign -> $($j.out)"
  & "$bt\apksigner.bat" sign --ks $ks --ks-pass "pass:$ksPass" `
    --out $j.out $aligned
  if ($LASTEXITCODE -ne 0) { throw "apksigner failed: $($j.in)" }

  Write-Host "[3] verify: $($j.out)"
  & "$bt\apksigner.bat" verify --print-certs $j.out | Select-Object -First 4
  Remove-Item $aligned -Force
  Write-Host ("    OK  {0:N0} B" -f (Get-Item $j.out).Length) -ForegroundColor Green
}

Write-Host "`n全部完成。签名密钥: $ks (密码来自 KS_PASS / .keystore-pass.txt, 不入库)"
