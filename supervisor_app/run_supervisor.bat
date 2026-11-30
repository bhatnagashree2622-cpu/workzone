@echo off
setlocal EnableDelayedExpansion

REM =========================================================================
REM WORKZONE Supervisor - Debug run (Windows)
REM =========================================================================
REM Reads Supabase credentials from environment variables, or from a secure
REM local configuration file (workzone_local.env) if it exists.
REM Never hardcode credentials in this script or commit real values.
REM
REM The Admin website and this Supervisor app must use the SAME Supabase
REM project, so SUPABASE_URL / SUPABASE_ANON_KEY must match the Admin .env.
REM
REM Before running, set the variables:
REM   set SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co
REM   set SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_PUBLIC_KEY
REM =========================================================================

cd /d "%~dp0"

REM Load optional local config file (git-ignored, never commit real values).
if exist "workzone_local.env" (
    echo [INFO] Loading local config from workzone_local.env
    for /f "usebackq tokens=1,* delims=" %%a in ("workzone_local.env") do (
        set "%%a=%%b"
    )
)

if "%SUPABASE_URL%"=="" (
    echo.
    echo [ERROR] SUPABASE_URL is not set.
    echo       Set it in your environment or in workzone_local.env.
    echo       Example: set SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co
    echo.
    exit /b 1
)

if "%SUPABASE_ANON_KEY%"=="" (
    echo.
    echo [ERROR] SUPABASE_ANON_KEY is not set.
    echo       Set it in your environment or in workzone_local.env.
    echo       Example: set SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_PUBLIC_KEY
    echo.
    exit /b 1
)

echo [INFO] Running WORKZONE Supervisor (debug)
echo [INFO] Supabase URL: %SUPABASE_URL%

REM Build stamp so the running app can prove which binary it is.
SET "BUILD_TIMESTAMP=%DATE:~-4%%DATE:~3,2%%DATE:~0,2%T%TIME:~0,2%%TIME:~3,2%%TIME:~6,2%Z"

flutter run ^
  --dart-define=SUPABASE_URL=%SUPABASE_URL% ^
  --dart-define=SUPABASE_ANON_KEY=%SUPABASE_ANON_KEY% ^
  --dart-define=BUILD_TIMESTAMP=%BUILD_TIMESTAMP% ^
  --dart-define=BUILD_VERSION=1.0.0+1

endlocal
