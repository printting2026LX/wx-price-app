param([switch]$SnapshotOnly)
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = "utf-8"
Write-Host "视频号一键改价" -ForegroundColor Cyan
$pyExe = $null
foreach ($candidate in @("py", "python")) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        if ((& $candidate --version 2>&1 | Out-String) -match "Python 3") { $pyExe = $candidate; break }
    }
}
if (-not $pyExe) { Write-Host "没找到 Python 3，去 python.org 装官方版本再双击。" -ForegroundColor Yellow; Read-Host "按回车关闭"; exit 1 }

# 凭据只存这台电脑：用 Windows 自带加密（DPAPI）绑当前 Windows 账号，
# 文件拷到别的电脑解不开。不要把 creds.dat 发给任何人。
$credFile = Join-Path $PSScriptRoot "creds.dat"
function Protect($plain) { ConvertFrom-SecureString (ConvertTo-SecureString $plain -AsPlainText -Force) }
function Unprotect($enc) {
    $s = ConvertTo-SecureString $enc
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}
function Read-Secret($prompt) {
    $s = Read-Host $prompt -AsSecureString
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
}

if (Test-Path $credFile) {
    $c = Get-Content $credFile -Raw | ConvertFrom-Json
    $env:WXSHOP_APP_ID = Unprotect $c.wx_id
    $env:WXSHOP_APP_SECRET = Unprotect $c.wx_secret
    $env:FEISHU_APP_ID = Unprotect $c.fs_id
    $env:FEISHU_APP_SECRET = Unprotect $c.fs_secret
    $env:FEISHU_BASE_TOKEN = $c.base_token
    $env:FEISHU_TABLE_ID = $c.table_id
    Write-Host "已读取本机保存的凭据，直接开跑。" -ForegroundColor Green
} else {
    Write-Host "第一次运行，粘一次，以后双击直接跑，不用再输入。"
    $wxId = (Read-Host "粘贴微信小店 AppID").Trim()
    $wxSecret = Read-Secret "粘贴微信小店 AppSecret（不显示）"
    $fsId = (Read-Host "粘贴飞书应用 App ID").Trim()
    $fsSecret = Read-Secret "粘贴飞书应用 App Secret（不显示）"
    $link = Read-Host "粘贴飞书全品表链接"
    $baseToken = $null; $tableId = $null
    if ($link -match "base/([A-Za-z0-9]+)") { $baseToken = $Matches[1] }
    if ($link -match "table=([A-Za-z0-9]+)") { $tableId = $Matches[1] }
    if (-not $baseToken -or -not $tableId) {
        Write-Host "链接里没解析出表格信息，确认粘的是多维表格链接。" -ForegroundColor Yellow
        Read-Host "按回车关闭"; exit 1
    }
    @{
        wx_id = Protect $wxId; wx_secret = Protect $wxSecret
        fs_id = Protect $fsId; fs_secret = Protect $fsSecret
        base_token = $baseToken; table_id = $tableId
    } | ConvertTo-Json | Set-Content $credFile -Encoding UTF8
    $env:WXSHOP_APP_ID = $wxId; $env:WXSHOP_APP_SECRET = $wxSecret
    $env:FEISHU_APP_ID = $fsId; $env:FEISHU_APP_SECRET = $fsSecret
    $env:FEISHU_BASE_TOKEN = $baseToken; $env:FEISHU_TABLE_ID = $tableId
    Write-Host "已加密保存到本机 creds.dat（绑这台电脑的 Windows 账号，拷走解不开）。" -ForegroundColor Green
}

if ($SnapshotOnly) { & $pyExe "app.py" --snapshot } else { & $pyExe "app.py" }
$env:WXSHOP_APP_SECRET = $null; $env:FEISHU_APP_SECRET = $null
