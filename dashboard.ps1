param(
    [switch]$Browser,
    [int]$Port = 8765,
    [switch]$NoOpen
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# A dependency-free terminal dashboard for the local AI development team.
# It intentionally reads existing project state and never mutates tasks or Git.

function Write-Rule {
    param([string]$Label = "")
    $width = 78
    if ($Label) {
        Write-Host ("`n{0} {1} {2}" -f ("=" * 3), $Label.ToUpper(), ("=" * [Math]::Max(3, $width - $Label.Length - 5))) -ForegroundColor DarkCyan
    } else {
        Write-Host ("=" * $width) -ForegroundColor DarkGray
    }
}

function Write-Status {
    param([string]$Text, [string]$Color = "Gray")
    Write-Host $Text -ForegroundColor $Color
}

function Get-TaskRecords {
    $path = Join-Path $PSScriptRoot "workspace\tasks.json"
    if (-not (Test-Path $path)) { return @() }

    try {
        $json = Get-Content $path -Raw | ConvertFrom-Json
        if ($null -eq $json) { return @() }
        return @($json.PSObject.Properties | ForEach-Object {
            [PSCustomObject]@{
                Id = $_.Name
                Title = if ($_.Value.title) { [string]$_.Value.title } else { "Untitled task" }
                Status = if ($_.Value.status) { [string]$_.Value.status } else { "unknown" }
                Agent = if ($_.Value.assigned_to) { [string]$_.Value.assigned_to } elseif ($_.Value.agent) { [string]$_.Value.agent } else { "Unassigned" }
            }
        })
    } catch {
        Write-Status "Could not read workspace/tasks.json: $($_.Exception.Message)" "Red"
        return @()
    }
}

function Get-AgentSnapshot {
    $python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) { return @() }

    try {
        $raw = & $python -c @'
from dev_team.agent import root_agent
print(1 + len(root_agent.sub_agents))
for agent in root_agent.sub_agents:
    print(agent.name + chr(124) + str(len(agent.tools)))
'@ 2>&1

        $lines = @($raw | Where-Object { $_ -match "\|" })
        return @($lines | ForEach-Object {
            $parts = $_ -split "\|", 2
            [PSCustomObject]@{ Name = $parts[0]; Tools = [int]$parts[1] }
        })
    } catch {
        return @()
    }
}

function Get-GitSnapshot {
    try {
        $lines = @(git -C (Join-Path $PSScriptRoot "workspace") status --short 2>&1)
        $exitCode = $LASTEXITCODE
        return [PSCustomObject]@{
            Available = ($exitCode -eq 0)
            Changed = if ($exitCode -eq 0) { @($lines | Where-Object { $_ -and $_.Trim() }).Count } else { 0 }
            Lines = $lines
            Error = if ($exitCode -ne 0) { ($lines -join " ") } else { "" }
        }
    } catch {
        return [PSCustomObject]@{ Available = $false; Changed = 0; Lines = @(); Error = $_.Exception.Message }
    }
}

Clear-Host
$now = Get-Date -Format "ddd, MMM d yyyy  |  h:mm:ss tt"
$tasks = @(Get-TaskRecords)
$agents = @(Get-AgentSnapshot)
$git = Get-GitSnapshot
$approval = @($tasks | Where-Object { $_.Status -eq "awaiting_approval" })
$active = @($tasks | Where-Object { $_.Status -in @("assigned", "in_progress", "testing", "review") })
$blocked = @($tasks | Where-Object { $_.Status -eq "blocked" })
$done = @($tasks | Where-Object { $_.Status -in @("completed", "complete", "done") })

Write-Host ""
Write-Host "  AI DEVELOPMENT TEAM" -ForegroundColor Cyan
Write-Host "  Operations dashboard                                      $now" -ForegroundColor DarkGray
Write-Host "  Local orchestration  |  Human approval boundary  |  Read-only view" -ForegroundColor DarkCyan

Write-Rule "System pulse"
$agentCount = if ($agents.Count) { $agents.Count + 1 } else { 0 }
$agentText = if ($agentCount) { "$agentCount online" } else { "unavailable" }
$agentColor = if ($agentCount) { "Green" } else { "Yellow" }
Write-Host ("  {0,-22} {1,-22} {2,-22} {3}" -f "AGENTS  $agentText", "ACTIVE  $($active.Count)", "APPROVAL  $($approval.Count)", "BLOCKED  $($blocked.Count)" ) -ForegroundColor White
Write-Host ("  {0,-22} {1,-22} {2,-22} {3}" -f "TASKS   $($tasks.Count) total", "DONE    $($done.Count)", $(if ($git.Available) { "GIT     $($git.Changed) changed" } else { "GIT     unavailable" }), "MODEL   Ollama / Qwen3 1.7B") -ForegroundColor DarkGray
Write-Host "  Status: " -NoNewline -ForegroundColor DarkGray
$systemReady = $git.Available -and $agents.Count -gt 0
Write-Status $(if ($systemReady) { "READY" } else { "DEGRADED" }) $(if ($systemReady) { $agentColor } else { "Yellow" })

Write-Rule "Work queue"
if ($tasks.Count -eq 0) {
    Write-Status "  No tasks recorded yet. Create a task through the Development Director to begin." "Yellow"
} else {
    $tasks | Sort-Object Status, Id | Select-Object -First 12 | ForEach-Object {
        $statusColor = switch ($_.Status) {
            "awaiting_approval" { "Magenta" }
            "blocked" { "Red" }
            "completed" { "Green" }
            "complete" { "Green" }
            "done" { "Green" }
            "testing" { "Cyan" }
            "review" { "Blue" }
            default { "Yellow" }
        }
        $title = if ($_.Title.Length -gt 42) { $_.Title.Substring(0, 39) + "..." } else { $_.Title }
        Write-Host ("  {0,-12} {1,-46} " -f $_.Status.ToUpper(), $title) -NoNewline -ForegroundColor $statusColor
        Write-Host $_.Agent -ForegroundColor DarkGray
    }
    if ($tasks.Count -gt 12) { Write-Status "  ... and $($tasks.Count - 12) more task(s)" "DarkGray" }
}

Write-Rule "Approval queue"
if ($approval.Count -eq 0) {
    Write-Status "  Nothing waiting for human approval." "Green"
} else {
    $approval | ForEach-Object {
        Write-Host "  ! $($_.Id)  " -NoNewline -ForegroundColor Magenta
        Write-Host $_.Title -ForegroundColor White
    }
    Write-Status "  Review changes with .\approve.ps1 when ready." "DarkGray"
}

Write-Rule "Team coverage"
if ($agents.Count -eq 0) {
    Write-Status "  Agent inventory unavailable. Check the virtual environment and dev_team imports." "Yellow"
} else {
    $agents | Group-Object { if ($_.Tools -gt 0) { "TOOL ENABLED" } else { "STANDBY" } } | ForEach-Object {
        $color = if ($_.Name -eq "TOOL ENABLED") { "Green" } else { "DarkGray" }
        Write-Host ("  {0,-16} {1,2} agents" -f $_.Name, $_.Count) -ForegroundColor $color
    }
    $toolUsers = @($agents | Where-Object { $_.Tools -gt 0 })
    if ($toolUsers.Count) {
        Write-Host "  Connected specialists: " -NoNewline -ForegroundColor DarkGray
        Write-Host (($toolUsers | ForEach-Object { $_.Name }) -join ", ") -ForegroundColor Gray
    }
}

Write-Rule "Repository"
if (-not $git.Available) {
    Write-Status "  Git status unavailable; no clean-state claim was made." "Yellow"
    Write-Status "  $($git.Error)" "DarkGray"
} elseif ($git.Changed -eq 0) {
    Write-Status "  Working tree clean" "Green"
} else {
    Write-Status "  $($git.Changed) changed path(s) in workspace" "Yellow"
    $git.Lines | Select-Object -First 8 | ForEach-Object { Write-Host "  $_" -ForegroundColor DarkGray }
    if ($git.Changed -gt 8) { Write-Status "  ... and $($git.Changed - 8) more" "DarkGray" }
}

Write-Host ""
Write-Host "  Dashboard complete  |  Browser command center: .\dashboard.ps1 -Browser" -ForegroundColor DarkCyan
Write-Host ""

if ($Browser) {
    $python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        $python = (Get-Command python -ErrorAction Stop).Source
    }

    $server = Start-Process -FilePath $python `
        -ArgumentList @((Join-Path $PSScriptRoot "dashboard_server.py"), "--host", "127.0.0.1", "--port", $Port) `
        -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
    Start-Sleep -Milliseconds 500
    $url = "http://127.0.0.1:$Port/"
    if (-not $NoOpen) { Start-Process $url | Out-Null }
    Write-Host "  Browser dashboard: $url  (server PID $($server.Id))" -ForegroundColor Cyan
    Write-Host "  Stop the local server with: Stop-Process -Id $($server.Id)" -ForegroundColor DarkGray
}
