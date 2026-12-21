$ErrorActionPreference = "Stop"
$workspace = Join-Path $PSScriptRoot "workspace"

Set-Location $workspace

Write-Host "`n=== APPROVAL CHECK ===" -ForegroundColor Cyan

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $python = (Get-Command python -ErrorAction Stop).Source
}

& $python -m pytest . -q
if ($LASTEXITCODE -ne 0) {
    Write-Host "Tests failed. Commit blocked." -ForegroundColor Red
    exit 1
}

git status --short
if ($LASTEXITCODE -ne 0) {
    Write-Host "Git status failed. Approval blocked; fix the repository trust/configuration first." -ForegroundColor Red
    exit 1
}

Write-Host "`nReview the files above before approving."
$files = Read-Host "Enter filenames to commit, separated by commas"

$selected = @($files.Split(",") | ForEach-Object { $_.Trim() } |
    Where-Object { $_ })

if ($selected.Count -eq 0) {
    Write-Host "No files selected. Commit blocked."
    exit 1
}

foreach ($file in $selected) {
    if ([System.IO.Path]::IsPathRooted($file) -or
        $file -match '(^|[\\/])\.\.([\\/]|$)' -or
        -not $file.EndsWith(".py") -or
        -not (Test-Path -LiteralPath $file -PathType Leaf)) {
        throw "Invalid Python file inside workspace: $file"
    }
}

git add -- $selected
if ($LASTEXITCODE -ne 0) { throw "Git staging failed" }

git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw "Git checks failed" }

$staged = @(git diff --cached --name-only)
if ($LASTEXITCODE -ne 0 -or $staged.Count -eq 0) { throw "No staged changes available for approval" }
foreach ($file in $staged) {
    if ($selected -notcontains $file) { throw "Unexpected staged path: $file" }
}

git diff --cached --stat

$approval = Read-Host "Type APPROVE to authorize this commit"

if ($approval -cne "APPROVE") {
    git reset -- $selected
    Write-Host "Commit canceled."
    exit
}

git commit -m "Approved development changes"
if ($LASTEXITCODE -ne 0) { throw "Commit failed" }

Write-Host "Commit approved and created!" -ForegroundColor Green
