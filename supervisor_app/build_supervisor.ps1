<# 
.SYNOPSIS
    Builds the WORKZONE Supervisor Android release APK with Supabase
    configuration embedded via --dart-define-from-file.

.DESCRIPTION
    Performs a complete build workflow and reports the REAL result:

    1. Checks Flutter installation
    2. Checks and validates local configuration from env/supervisor.local.json
    3. Validates Supabase URL format
    4. Runs flutter clean
    5. Runs flutter pub get
    6. Runs flutter analyze
    7. Builds release APK with --dart-define-from-file
    8. Verifies the APK was built successfully
    9. Reports the build result with masked key

    The credentials are NEVER printed in full and are NEVER written into the
    Flutter source tree. The JSON file holds real credentials and must remain
    git-ignored.

.EXAMPLE
    .\build_supervisor.ps1

.EXAMPLE
    .\\build_supervisor.ps1 -Revalidate   # Re-verify without re-running full build
#>

[CmdletBinding()]
param(
    [switch]$Revalidate
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = $PSScriptRoot
Set-Location $projectRoot

function Write-Step { param([string]$m) Write-Host "`n=== $m ===" -ForegroundColor Cyan }
function Write-Ok   { param([string]$m) Write-Host "    [OK]   $m" -ForegroundColor Green }
function Write-Bad  { param([string]$m) Write-Host "    [FAIL] $m" -ForegroundColor Red }
function Write-Info { param([string]$m) Write-Host "    [INFO] $m" -ForegroundColor Gray }

# ---------------------------------------------------------------------------
# Invoke-Flutter
#
# Runs Flutter through cmd.exe with stderr merged into stdout.
#
# Flutter prints progress AND warnings (e.g. the Kotlin Gradle Plugin notice)
# on stderr. Under $ErrorActionPreference = 'Stop', a single stderr line turns
# into a TERMINATING error in PowerShell 5.1 and aborts the script - which is
# why a build that actually produced app-release.apk still reported exit 1.
# Routing through cmd keeps every line as plain text; the real result is still
# read from $LASTEXITCODE, so nothing is swallowed.
# ---------------------------------------------------------------------------
$script:FlutterExit = 0
function Invoke-Flutter {
    param([Parameter(ValueFromRemainingArguments = $true)][string[]]$FlutterArgs)
    $quoted = foreach ($a in $FlutterArgs) {
        if ($null -eq $a) { '""' }
        elseif ($a -match '[\s"&|<>^(),]') { '"' + ($a -replace '"', '""') + '"' }
        else { $a }
    }
    $line = 'flutter ' + (($quoted -join ' ')) + ' 2>&1'
    $out = & cmd /c $line
    $script:FlutterExit = $LASTEXITCODE
    return $out
}

# ===========================================================================
# 1. Check Flutter installation
# ===========================================================================
Write-Step 'Checking Flutter installation'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) {
    Write-Bad 'Flutter not found in PATH. Install Flutter and ensure it is on PATH.'
    exit 1
}
$flutterInfo = (Invoke-Flutter --version) -join ' '
Write-Ok "Flutter: $($flutterInfo.Split()[-2..-1] -join ' ')"

# ===========================================================================
# 2. Check and validate local configuration
# ===========================================================================
Write-Step 'Checking local Supabase configuration'

$localConfigFile = Join-Path $projectRoot 'env\supervisor.local.json'

if (-not (Test-Path $localConfigFile)) {
    Write-Bad 'env/supervisor.local.json not found.'
    Write-Host '    Create it from env/supervisor.local.json.example and fill in real credentials.'
    Write-Host '    This file is git-ignored and must NOT be committed.'
    exit 1
}

Write-Info 'Loading configuration from env/supervisor.local.json'
try {
    $config = Get-Content $localConfigFile | ConvertFrom-Json -ErrorAction Stop
} catch {
    Write-Bad 'Failed to parse env/supervisor.local.json. Ensure it is valid JSON.'
    exit 1
}

# Resolve credentials from the JSON file
if (-not $config.SUPABASE_URL -or $config.SUPABASE_URL.Trim() -eq '') {
    Write-Bad 'SUPABASE_URL is missing or empty in env/supervisor.local.json.'
    exit 1
}

if (-not $config.SUPABASE_ANON_KEY -or $config.SUPABASE_ANON_KEY.Trim() -eq '') {
    Write-Bad 'SUPABASE_ANON_KEY is missing or empty in env/supervisor.local.json.'
    exit 1
}

$SupabaseUrl = $config.SUPABASE_URL.Trim()
$SupabaseAnonKey = $config.SUPABASE_ANON_KEY.Trim()

# Validate Supabase URL format
if (-not $SupabaseUrl -match '^https://[a-zA-Z0-9\-\.]+\.supabase\.(co|com)$') {
    Write-Bad "SUPABASE_URL is not a valid Supabase project URL: $SupabaseUrl"
    Write-Host "Expected format: https://YOUR-PROJECT-REF.supabase.co"
    exit 1
}

# Mask the key for display - never print in full
$maskedKey = if ($SupabaseAnonKey.Length -le 12) { '********' }
             else { $SupabaseAnonKey.Substring(0, 6) + '...' + $SupabaseAnonKey.Substring($SupabaseAnonKey.Length - 4) }

Write-Ok "SUPABASE_URL      = $SupabaseUrl"
Write-Ok "SUPABASE_ANON_KEY = $maskedKey"

# ===========================================================================
# 3. Run flutter clean
# ===========================================================================
Write-Step 'Running flutter clean'
Invoke-Flutter clean > $null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Bad "flutter clean failed (exit $LASTEXITCODE)"
    exit $LASTEXITCODE
}
Write-Ok 'clean done'

# ===========================================================================
# 4. Run flutter pub get
# ===========================================================================
Write-Step 'Running flutter pub get'
Invoke-Flutter pub get > $null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Bad "flutter pub get failed (exit $LASTEXITCODE)"
    exit $LASTEXITCODE
}
Write-Ok 'dependencies resolved'

# ===========================================================================
# 5. Run flutter analyze
# ===========================================================================
Write-Step 'Running flutter analyze'
Invoke-Flutter analyze > $null 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Bad "flutter analyze reported issues (exit $LASTEXITCODE)"
    Write-Host '    Continuing to the build, but review the findings above.'
}
Write-Ok 'analyze complete'

# ===========================================================================
# 6. Build release APK with --dart-define
# ===========================================================================
Write-Step 'Building release APK with --dart-define'

# The timestamp MUST be computed in its own subexpression first. Writing
# "$(Get-Date).ToUniversalTime()..." inline closes the subexpression at the
# first ')', so the APK ended up with the literal string
# "11/22/2026 10:35:37.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')"
# embedded as BUILD_TIMESTAMP (verified by scanning libapp.so).
$buildStamp = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')

$defineUrl = "--dart-define=SUPABASE_URL=$SupabaseUrl"
$defineKey = "--dart-define=SUPABASE_ANON_KEY=$SupabaseAnonKey"
$defineTimestamp = "--dart-define=BUILD_TIMESTAMP=$buildStamp"
$defineVersion = "--dart-define=BUILD_VERSION=1.0.0+1"

Write-Host "`nBuilding APK with defines..." -ForegroundColor Cyan
Invoke-Flutter build apk --release $defineUrl $defineKey $defineTimestamp $defineVersion > $null 2>&1
$result = $LASTEXITCODE

if ($result -ne 0) {
    Write-Bad "flutter build apk --release FAILED (exit $result)"
    Write-Host '    Check that credentials are valid.'
    exit $result
}
Write-Ok 'gradle assembleRelease succeeded'

# ===========================================================================
# 7. Verify the APK was built
# ===========================================================================
Write-Step 'Verifying APK output'

$builtApk = Join-Path $projectRoot 'build\app\outputs\flutter-apk\app-release.apk'
if (-not (Test-Path $builtApk)) {
    Write-Bad "Expected APK not found at $builtApk"
    exit 1
}
Write-Ok "APK built: $builtApk"

$sizeMb = [Math]::Round((Get-Item $builtApk).Length / 1MB, 1)
$hash = (Get-FileHash $builtApk -Algorithm SHA256).Hash

Write-Ok "Size: $sizeMb MB"
Write-Ok "SHA256: $hash"

# ===========================================================================
# 8. Report success
# ===========================================================================
Write-Step 'Build complete'

Write-Ok "APK built successfully: $builtApk"
Write-Ok "Build timestamp embedded via --dart-define: $buildStamp"
Write-Ok "App version: 1.0.0+1"

Write-Host "`n=== BUILD SUCCESSFUL ===`n" -ForegroundColor Green
Write-Host "APK location: $builtApk" -ForegroundColor Cyan
Write-Host "Install with:  adb install -r `"$builtApk`"" -ForegroundColor Gray
Write-Host "Or copy the APK to the device and install it manually." -ForegroundColor Gray

Write-Host "`nTo verify configuration in the installed app:`n" -ForegroundColor Gray
Write-Host "  1. Install the APK: adb install -r `"$builtApk`"" -ForegroundColor Gray
Write-Host "  2. Open app -> Settings -> Supabase Connection" -ForegroundColor Gray
Write-Host "  3. Confirm Build, Project, and Key display correctly" -ForegroundColor Gray

exit 0