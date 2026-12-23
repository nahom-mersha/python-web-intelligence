[CmdletBinding()]
param(
    # Test-only injection. Normal execution has no arguments and always uses
    # the project's .venv interpreter. The explicit switch prevents accidental
    # use as a production pipeline bypass.
    [Parameter(DontShow = $true)]
    [string]$TestPythonExecutable,
    [Parameter(DontShow = $true)]
    [switch]$TestMode
    ,
    [Parameter(DontShow = $true)]
    [string]$TestLogPath
)

# Resolve paths from this script, not from the caller's current directory.
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "..")).Path
$PythonPath = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$LogDirectory = Join-Path $ProjectRoot "logs"
$LogPath = Join-Path $LogDirectory "morning.log"

function Write-WrapperLog {
    param([string]$Message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss zzz"
    Add-Content -LiteralPath $LogPath -Value ("{0} {1}" -f $timestamp, $Message) -Encoding UTF8
}

try {
    if ($TestPythonExecutable -and -not $TestMode) {
        throw "TestPythonExecutable requires TestMode."
    }
    if ($TestMode) {
        if (-not $TestPythonExecutable) {
            throw "TestMode requires TestPythonExecutable."
        }
        $PythonPath = $TestPythonExecutable
        if ($TestLogPath) {
            $LogPath = $TestLogPath
            $LogDirectory = Split-Path -Parent $LogPath
        }
    }
    New-Item -ItemType Directory -Path $LogDirectory -Force -ErrorAction Stop | Out-Null

    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        Write-WrapperLog "ERROR: Python executable not found at $PythonPath"
        exit 1
    }

    Write-WrapperLog "START: daily pipeline"
    Push-Location -LiteralPath $ProjectRoot -ErrorAction Stop
    try {
        # Capture native stdout and stderr in the same UTF-8 log. Save the exit
        # code immediately; later logging must not replace it. The explicit
        # Out-File encoding is compatible with Windows PowerShell 5.1.
        & $PythonPath -m web_intelligence --run-daily-report --send-email 2>&1 |
            Out-File -LiteralPath $LogPath -Append -Encoding UTF8
        $PythonExitCode = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }

    switch ($PythonExitCode) {
        0 { $Status = "SUCCESS" }
        2 { $Status = "PARTIAL SUCCESS" }
        default { $Status = "FAILURE" }
    }
    Write-WrapperLog ("END: daily pipeline status={0} exit_code={1}" -f $Status, $PythonExitCode)
    exit $PythonExitCode
}
catch {
    try {
        Write-WrapperLog ("ERROR: wrapper failure: {0}" -f $_.Exception.Message)
    }
    catch {
        # If logging itself is unavailable, still return a failure to the caller.
    }
    exit 1
}
