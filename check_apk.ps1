Add-Type -AssemblyName System.IO.Compression.FileSystem

$cfg = Get-Content 'D:\company projects\workzone\supervisor_app\env\supervisor.local.json' -Raw | ConvertFrom-Json
$realUrl = "$($cfg.SUPABASE_URL)".Trim()
$realKey = "$($cfg.SUPABASE_ANON_KEY)".Trim()
$urlSlice = $realUrl.Substring(10, 20)
$keySlice = $realKey.Substring(20, 20)

$apkPath = 'D:\company projects\workzone\supervisor_app\build\app\outputs\flutter-apk\app-release.apk'
$apk = [System.IO.Compression.ZipFile]::OpenRead($apkPath)
$entry = $apk.Entries | Where-Object { $_.FullName -eq 'lib/arm64-v8a/libapp.so' } | Select-Object -First 1
$stream = $entry.Open()
$ms = New-Object System.IO.MemoryStream
$stream.CopyTo($ms)
$stream.Close()
$bytes = $ms.ToArray()
$ms.Close()
$apk.Dispose()
$ascii = [System.Text.Encoding]::ASCII.GetString($bytes)

$urlOk = $ascii -like "*$urlSlice*"
$keyOk = $ascii -like "*$keySlice*"
$vdev  = $ascii -like "*vdev*"
$unst  = $ascii -like "*unstamped*"

Write-Host ("real Supabase URL value present : {0}" -f $urlOk)
Write-Host ("real anon key value present     : {0}" -f $keyOk)
Write-Host ("'vdev' placeholder present      : {0}  (must be False)" -f $vdev)
Write-Host ("'unstamped' placeholder present : {0}  (must be False)" -f $unst)

if ($urlOk -and $keyOk -and -not $vdev -and -not $unst) {
    Write-Host "`nRESULT: APK IS CORRECTLY CONFIGURED" -ForegroundColor Green
} else {
    Write-Host "`nRESULT: APK STILL MISSING CONFIG" -ForegroundColor Red
}
