$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$taskCandidates = @()
if ($env:BRITSMAID_PYTHON) { $taskCandidates += $env:BRITSMAID_PYTHON }
# Recent desktop runtimes live in versioned Windows packages rather than the old cache.
if (Get-Command Get-AppxPackage -ErrorAction SilentlyContinue) {
    $taskPackages = Get-AppxPackage -Name '*CodexPrimaryRuntime*' -ErrorAction SilentlyContinue | Sort-Object Version -Descending
    foreach ($taskPackage in $taskPackages) {
        $taskCandidates += Join-Path $taskPackage.InstallLocation 'dependencies\python\python.exe'
    }
}
$taskCandidates += Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe'
$taskCandidates += Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$taskSystemPython = Get-Command python.exe -ErrorAction SilentlyContinue
if ($taskSystemPython -and $taskSystemPython.Source -notmatch '\\Microsoft\\WindowsApps\\python.exe$') { $taskCandidates += $taskSystemPython.Source }
foreach ($taskPython in ($taskCandidates | Select-Object -Unique)) {
    if (-not (Test-Path -LiteralPath $taskPython)) { continue }
    try {
        & $taskPython -c "import sys; sys.path[:0] = ['.release-deps', '.local-deps']; import flask, waitress, PIL, icalendar, recurring_ical_events, cryptography" 2>$null
    } catch { continue }
    if ($LASTEXITCODE -ne 0) { continue }
    Write-Host 'Website: http://127.0.0.1:8000/  |  Admin: http://127.0.0.1:8000/admin'
    & $taskPython app.py
    exit $LASTEXITCODE
}
throw 'No suitable Python environment was found. Install Python and the packages in requirements.txt, or set BRITSMAID_PYTHON to a working python.exe.'
