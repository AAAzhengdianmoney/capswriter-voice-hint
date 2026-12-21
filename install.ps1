<#
.SYNOPSIS
    安装 / 卸载 CapsWriter-Offline 语音输入状态提示浮窗与开机自启。
.DESCRIPTION
    默认：在当前用户的“启动”文件夹写入 CapsWriter-Offline.vbs。
    -Admin：改为创建计划任务（最高权限、登录时触发，不弹 UAC），适合需要在管理员终端里使用语音输入的情况。
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -CapsWriterDir "D:\Tools\CapsWriter-Offline\app\CapsWriter-Offline"
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -CapsWriterDir "D:\Tools\CapsWriter-Offline\app\CapsWriter-Offline" -Admin
.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -Uninstall
#>
[CmdletBinding()]
param(
    [string]$CapsWriterDir,
    [switch]$Uninstall,
    [switch]$NoStart,
    [switch]$Admin
)

$ErrorActionPreference = 'Stop'
$startup = [Environment]::GetFolderPath('Startup')
$vbsName = 'CapsWriter-Offline.vbs'
$taskName = 'CapsWriter-Offline'

if ($Uninstall) {
    $startupVbs = Join-Path $startup $vbsName
    if (Test-Path $startupVbs) { Remove-Item $startupVbs -Force; Write-Host "已移除开机自启: $startupVbs" }
    $task = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($task) { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false; Write-Host "已移除计划任务: $taskName" }
    $launcher = Join-Path $PSScriptRoot 'startup_launcher.vbs'
    if (Test-Path $launcher) { Remove-Item $launcher -Force }
    return
}

# 定位 CapsWriter-Offline 目录（含 start_client.exe）
if (-not $CapsWriterDir) {
    $guess = Join-Path $PSScriptRoot '..\app\CapsWriter-Offline'
    if (Test-Path (Join-Path $guess 'start_client.exe')) { $CapsWriterDir = (Resolve-Path $guess).Path }
}
if ($CapsWriterDir) {
    $probe = Join-Path $CapsWriterDir 'app\CapsWriter-Offline\start_client.exe'
    if ((Test-Path (Join-Path $CapsWriterDir 'start_client.exe')) -eq $false -and (Test-Path $probe)) {
        $CapsWriterDir = (Resolve-Path (Join-Path $CapsWriterDir 'app\CapsWriter-Offline')).Path
    }
}
if (-not $CapsWriterDir -or -not (Test-Path (Join-Path $CapsWriterDir 'start_client.exe'))) {
    throw '找不到 CapsWriter-Offline 目录（需要包含 start_client.exe）。请用 -CapsWriterDir 指定。'
}
$CapsWriterDir = (Resolve-Path $CapsWriterDir).Path

$hint = Join-Path $PSScriptRoot 'voice_hint.pyw'
if (-not (Test-Path $hint)) { throw "找不到 voice_hint.pyw: $hint" }
$hint = (Resolve-Path $hint).Path

# 定位 pythonw.exe
$pythonw = $null
try { $pythonw = (Get-Command pythonw.exe -ErrorAction Stop).Source } catch {}
if (-not $pythonw) {
    try {
        $py = (Get-Command python.exe -ErrorAction Stop).Source
        $cand = Join-Path (Split-Path $py) 'pythonw.exe'
        if (Test-Path $cand) { $pythonw = $cand }
    } catch {}
}
if (-not $pythonw) { throw '未找到 pythonw.exe，请先安装 Python 3（安装时勾选 Add python.exe to PATH）。' }

# 生成 VBS（用 Chr(34) 表示引号，避免引号嵌套问题）
$vbs = @(
    'Option Explicit'
    'Dim sh, appDir, py, hint'
    'Set sh = CreateObject("WScript.Shell")'
    ('appDir = "' + $CapsWriterDir + '"')
    ('py = "' + $pythonw + '"')
    ('hint = "' + $hint + '"')
    'sh.CurrentDirectory = appDir'
    'sh.Run Chr(34) & appDir & "\start_server.exe" & Chr(34), 1, False'
    'sh.Run Chr(34) & appDir & "\start_client.exe" & Chr(34), 1, False'
    'sh.Run Chr(34) & py & Chr(34) & " " & Chr(34) & hint & Chr(34) & " " & Chr(34) & appDir & Chr(34), 0, False'
)

if ($Admin) {
    $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) { throw '使用 -Admin 需要以管理员身份打开 PowerShell（右键 → 以管理员身份运行）。' }
    $vbsPath = Join-Path $PSScriptRoot 'startup_launcher.vbs'
    Set-Content -Path $vbsPath -Value $vbs -Encoding Unicode
    $oldVbs = Join-Path $startup $vbsName
    if (Test-Path $oldVbs) { Remove-Item $oldVbs -Force }
    $user = "$env:USERDOMAIN\$env:USERNAME"
    $action = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('"' + $vbsPath + '"')
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'CapsWriter 离线语音输入（管理员权限启动）' -Force | Out-Null
    Write-Host "已创建管理员权限计划任务: $taskName（登录时自动启动，不弹 UAC）"
    if (-not $NoStart) {
        Start-ScheduledTask -TaskName $taskName
        Write-Host '已立即启动（管理员权限）。'
    }
} else {
    $vbsPath = Join-Path $startup $vbsName
    Set-Content -Path $vbsPath -Value $vbs -Encoding Unicode
    Write-Host "已写入开机自启: $vbsPath"
    if (-not $NoStart) {
        Start-Process -FilePath 'wscript.exe' -ArgumentList ('"' + $vbsPath + '"')
        Write-Host '已立即启动（服务端、客户端、提示浮窗）。'
    }
}
Write-Host '完成。下次登录 Windows 会自动启动。'
