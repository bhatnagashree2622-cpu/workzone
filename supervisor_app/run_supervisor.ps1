<#
.SYNOPSIS
    Runs the WORKZONE Supervisor app with Supabase credentials injected.

.DESCRIPTION
    `flutter run` on its own compiles the app with NO --dart-define values, so
    SupabaseConfig.url / anonKey come out empty and the app can only show the
    configuration-error screen. This wrapper reads the same local secrets file
    the release build uses (env/supabase.local.json -> supervisor.local.json)
    and passes them to flutter run, so a plain run always has credentials.

.EXAMPLE
    .\run_supervisor.ps1                 # flutter run on the attached device
    .\run_supervisor.ps1 -Debug          # explicit debug mode (default)
    .\run_supervisor.ps1 -Release        # run the release build
#>

[CmdletBinding()]
param(
    [switch]$Release,
    [string[]]$ExtraArgs = @()
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$projectRoot = $PSScriptRoot
Set-Location $projectRoot

function Write-Step { param([string]$m) Write-Host "`n=== $m ===" -ForegroundColor Cyan }
function Write-Ok   { param([string]$m) Write-Host "    [OK]   $m" -ForegroundColor Green }
function Write-Bad  { param([string]$m) Write-Host "    [FAIL] $m" -ForegroundColor Red }
function Write-Info { param([string]$m) Write-Host "    [INFO] $m" -ForegroundColor Gray }

# Same stderr-safe wrapper as build_supervisor.ps1: Flutter prints progress and
# warnings on stderr, which must never become a terminating PowerShell error.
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

# ---------------------------------------------------------------------------
# Load credentials
# ---------------------------------------------------------------------------
Write-Step 'Loading Supabase configuration'
$localConfigFile = Join-Path $projectRoot 'env\supervisor.local.json'
if (-not (Test-Path $localConfigFile)) {
    Write-Bad "Missing $localConfigFile"
    Write-Host '    Create it from env/supervisor.local.json.example and fill in real credentials.'
    exit 1
}
try {
    $config = Get-Content $localConfigFile -Raw | ConvertFrom-Json -ErrorAction Stop
} catch {
    Write-Bad 'env/supervisor.local.json is not valid JSON.'
    exit 1
}

$SupabaseUrl = "$($config.SUPABASE_URL)".Trim()
$SupabaseAnonKey = "$($config.SUPABASE_ANON_KEY)".Trim()
if ($SupabaseUrl -eq '' -or $SupabaseAnonKey -eq '') {
    Write-Bad 'SUPABASE_URL / SUPABASE_ANON_KEY are empty in env/supervisor.local.json.'
    exit 1
}
if ($SupabaseUrl -notmatch '^https://[a-zA-Z0-9\-\.]+\.supabase\.(co|com)$') {
    Write-Bad "SUPABASE_URL is not a valid Supabase project URL: $SupabaseUrl"
    exit 1
}

$maskedKey = if ($SupabaseAnonKey.Length -le 12) { '********' }
             else { $SupabaseAnonKey.Substring(0, 6) + '...' + $SupabaseAnonKey.Substring($SupabaseAnonKey.Length - 4) }
Write-Ok "SUPABASE_URL      = $SupabaseUrl"
Write-Ok "SUPABASE_ANON_KEY = $maskedKey"

# ---------------------------------------------------------------------------
# flutter run with the defines
# ---------------------------------------------------------------------------
$mode = if ($Release) { 'apk --release' } else { 'run' }
Write-Step "flutter $mode (with credentials)"

$defineUrl  = "--dart-define=SUPABASE_URL=$SupabaseUrl"
$defineKey  = "--dart-define=SUPABASE_ANON_KEY=$SupabaseAnonKey"
$defineTs   = "--dart-define=BUILD_TIMESTAMP=$((Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ'))"
$defineVer  = '--dart-define=BUILD_VERSION=1.0.0+1'

# flutter run streams interactively - do NOT swallow its output here.
& cmd /c "flutter $mode $defineUrl $defineKey $defineTs $defineVer $($ExtraArgs -join ' ') 2>&1"
exit $LASTEXITCODE
