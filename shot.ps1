$adb = "C:\Users\nagas\AppData\Local\Android\Sdk\platform-tools\adb.exe"
$shot = "D:\company projects\workzone\app_screen.png"

& $adb shell input keyevent KEYCODE_WAKEUP 2>&1 | Out-Null
Start-Sleep -Milliseconds 400
& $adb shell wm dismiss-keyguard 2>&1 | Out-Null
Start-Sleep -Milliseconds 400

if (Test-Path $shot) { Remove-Item $shot -Force }
cmd /c "`"$adb`" exec-out screencap -p > `"$shot`""

if (Test-Path $shot) {
    Write-Host "screenshot: $((Get-Item $shot).Length) bytes"
} else {
    Write-Host "failed"
}
