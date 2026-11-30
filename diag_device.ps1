$adb = "C:\Users\nagas\AppData\Local\Android\Sdk\platform-tools\adb.exe"
$apk = "D:\company projects\workzone\supervisor_app\build\app\outputs\flutter-apk\app-release.apk"

# Keep device awake - streamed/pm install stalls when the phone dozes
& $adb shell input keyevent KEYCODE_WAKEUP 2>&1 | Out-Null
Start-Sleep -Milliseconds 400
& $adb shell wm dismiss-keyguard 2>&1 | Out-Null
Start-Sleep -Milliseconds 400
& $adb shell svc power stayon true 2>&1 | Out-Null

Write-Host "--- pushing APK ---"
& $adb push "$apk" /data/local/tmp/wz.apk 2>&1 | Select-Object -Last 1 | ForEach-Object { Write-Host $_ }

Write-Host "--- installing ---"
& $adb shell pm install -r /data/local/tmp/wz.apk 2>&1 | ForEach-Object { Write-Host $_ }
& $adb shell rm -f /data/local/tmp/wz.apk 2>&1 | Out-Null

Write-Host "`n--- installed ---"
& $adb shell dumpsys package com.workzone.supervisor_app 2>&1 |
    Select-String -Pattern "versionName|lastUpdateTime" | ForEach-Object { $_.Line.Trim() }

# Relaunch and check for errors
& $adb shell am force-stop com.workzone.supervisor_app 2>&1 | Out-Null
Start-Sleep -Milliseconds 500
& $adb logcat -c 2>&1 | Out-Null
& $adb shell monkey -p com.workzone.supervisor_app -c android.intent.category.LAUNCHER 1 2>&1 | Out-Null
Start-Sleep -Seconds 7

Write-Host "`n--- foreground ---"
& $adb shell dumpsys activity activities 2>&1 |
    Select-String -Pattern "topResumedActivity" | Select-Object -First 1 | ForEach-Object { $_.Line.Trim() }

Write-Host "`n--- errors in logcat ---"
$logs = & $adb logcat -d -t 500 2>&1
$hits = $logs | Select-String -Pattern "setup error|Configuration Error|Directionality|FATAL EXCEPTION|ML Kit|mlkit|AndroidRuntime" -CaseSensitive:$false
if ($hits) { $hits | Select-Object -Last 12 | ForEach-Object { Write-Host $_.Line } }
else { Write-Host "(none - clean launch)" }
