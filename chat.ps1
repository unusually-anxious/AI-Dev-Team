param(
    [string]$Agent = "development_director",
    [string]$Session = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $python = (Get-Command python -ErrorAction Stop).Source
}

$arguments = @("chat.py", "--agent", $Agent)
if ($Session) { $arguments += @("--session", $Session) }
& $python @arguments
exit $LASTEXITCODE
