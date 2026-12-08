<#
.SYNOPSIS
    Run one complete study: prepare, execute, panel, thesis, audit and review UI.

.PARAMETER Out
    Run directory. Defaults to runs/study-01.

.PARAMETER Driver
    Orchestration driver. Defaults to scripted.

.PARAMETER Llm
    live or fake. Defaults to live.

.PARAMETER Consult
    Enable the concurrent consultation panel.

.PARAMETER ConsultRunner
    ag2 or fake. Defaults to ag2.

.PARAMETER PanelRunner
    ag2, fake or none. Defaults to ag2.

.PARAMETER ThesisLlm
    live or fake. Defaults to live.

.PARAMETER Force
    Replace an existing run directory.

.PARAMETER NoUi
    Generate the review page without opening a browser.
#>
param(
    [string]$Out = "runs/study-01",
    [string]$Driver = "scripted",
    [ValidateSet("live", "fake")]
    [string]$Llm = "live",
    [switch]$Consult,
    [ValidateSet("ag2", "fake")]
    [string]$ConsultRunner = "ag2",
    [ValidateSet("ag2", "fake", "none")]
    [string]$PanelRunner = "ag2",
    [ValidateSet("live", "fake")]
    [string]$ThesisLlm = "live",
    [int]$TokenBudget = 20000,
    [double]$ConsultDeadline = 300,
    [int]$MaxRounds = 2,
    [switch]$Force,
    [switch]$NoUi
)

$ErrorActionPreference = "Stop"

$needAg2 = ($Consult -and $ConsultRunner -eq "ag2") -or ($PanelRunner -eq "ag2")
$use313 = $needAg2 -or $Driver -eq "crewai"

if ($use313 -and $Driver -in @("openhands", "temporal")) {
    throw "driver '$Driver' needs the default Python 3.14 environment; use a fake panel or no panel."
}

$uvArgs = @("run")
$extras = @()
$oldEnv = $env:UV_PROJECT_ENVIRONMENT
try {
    if ($use313) {
        $env:UV_PROJECT_ENVIRONMENT = ".venv313"
        $uvArgs += @("--python", "3.13")
    }
    if ($needAg2) {
        $extras += @("--extra", "ag2")
    }
    if ($Driver -eq "crewai") {
        $extras += @("--extra", "crewai")
    }
    $uvArgs += $extras
    $uvArgs += @(
        "ss", "study",
        "--out", $Out,
        "--driver", $Driver,
        "--llm", $Llm,
        "--consult-runner", $ConsultRunner,
        "--panel-runner", $PanelRunner,
        "--thesis-llm", $ThesisLlm,
        "--token-budget", "$TokenBudget",
        "--consult-deadline", "$ConsultDeadline",
        "--max-rounds", "$MaxRounds"
    )
    if ($Consult) { $uvArgs += "--consult" }
    if ($Force) { $uvArgs += "--force" }
    if ($NoUi) { $uvArgs += "--no-ui" }

    Write-Host "Running: uv $($uvArgs -join ' ')" -ForegroundColor DarkGray
    & uv @uvArgs
    $code = $LASTEXITCODE
}
finally {
    if ($null -eq $oldEnv) {
        Remove-Item Env:UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue
    }
    else {
        $env:UV_PROJECT_ENVIRONMENT = $oldEnv
    }
}
exit $code
