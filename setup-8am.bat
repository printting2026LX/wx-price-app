@echo off
cd /d %~dp0
powershell -NoProfile -ExecutionPolicy Bypass -Command "$a=New-ScheduledTaskAction -Execute 'powershell' -Argument '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%~dp0app.ps1\" -SnapshotOnly'; $t=New-ScheduledTaskTrigger -Daily -At 08:00; $s=New-ScheduledTaskSettingsSet -StartWhenAvailable; Register-ScheduledTask -TaskName 'WxPriceSnapshot8am' -Action $a -Trigger $t -Settings $s -Force"
echo.
echo Done: daily 08:00 snapshot. If PC was off, it runs after next power-on.
pause
