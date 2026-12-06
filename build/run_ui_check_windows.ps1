$ErrorActionPreference = 'Stop'
$script = Join-Path $PSScriptRoot 'check_ui_layout.py'
$action = New-ScheduledTaskAction -Execute 'C:\MRS-tools\Python\python.exe' -Argument ('"' + $script + '"')
$principal = New-ScheduledTaskPrincipal -UserId 'chenzhipeng' -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName 'MRS-UI-Check' -Action $action -Principal $principal -Force | Out-Null
Start-ScheduledTask -TaskName 'MRS-UI-Check'
