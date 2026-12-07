<#
.SYNOPSIS
    Run the five-driver comparison matrix and write a report.

.PARAMETER Drivers
    Drivers to run. Defaults to all five baselines.

.PARAMETER Runs
    Repetitions per driver. Defaults to three.

.PARAMETER StartRun
    First repetition index. Defaults to one; use with -Runs to add repetitions
    without replacing an existing live run-01.

.PARAMETER Llm
    fake for a zero-cost mechanics run, live for real model calls.

.PARAMETER Root
    Directory holding the comparison runs. Defaults to runs/compare.

.PARAMETER Spec
    Optional path to a LexemeSpec JSON or YAML file.

.PARAMETER TokenBudget
    Pack token budget passed to prepare-run. Defaults to 20000.

.PARAMETER Force
    Replace existing prepared run directories.

.NOTES
    In fake mode, OpenHands and Temporal are skipped because the CLI paths
    require Docker or the Temporal server respectively.
#>
param(
    [string[]]$Drivers = @("scripted", "langgraph", "crewai", "openhands", "temporal"),
    [int]$Runs = 3,
    [int]$StartRun = 1,
    [ValidateSet("fake", "live")]
    [string]$Llm = "fake",
    [string]$Root = "runs/compare",
    [string]$Spec = "",
    [int]$TokenBudget = 20000,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

function Invoke-Checked {
    param(
        [string]$Label,
        [scriptblock]$Command
    )
    Write-Host "== $Label"
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$Label failed with exit code $LASTEXITCODE"
    }
}

$offlineBlocked = @("openhands", "temporal")

foreach ($driver in $Drivers) {
    if ($Llm -eq "fake" -and $driver -in $offlineBlocked) {
        Write-Warning "Skipping $driver in fake mode: it needs Docker or the Temporal server."
        continue
    }

    $lastRun = $StartRun + $Runs - 1
    for ($index = $StartRun; $index -le $lastRun; $index++) {
        $runDir = Join-Path $Root (Join-Path $driver ("run-{0:D2}" -f $index))
        $prepareArgs = @(
            "run", "ss", "prepare-run",
            "--out", $runDir,
            "--approve",
            "--token-budget", "$TokenBudget"
        )
        if ($Spec) {
            $prepareArgs += @("--spec", $Spec)
        }
        if ($Force) {
            $prepareArgs += "--force"
        }
        Invoke-Checked "prepare $driver run $index" { & uv @prepareArgs }

        if ($driver -eq "crewai") {
            $previousEnvironment = $env:UV_PROJECT_ENVIRONMENT
            try {
                $env:UV_PROJECT_ENVIRONMENT = ".venv313"
                $runArgs = @(
                    "run", "--python", "3.13", "--extra", "crewai",
                    "ss", "run",
                    "--driver", "crewai",
                    "--llm", $Llm,
                    "--run", $runDir,
                    "--force"
                )
                Invoke-Checked "run crewai $index" { & uv @runArgs }
            }
            finally {
                if ($null -eq $previousEnvironment) {
                    Remove-Item Env:UV_PROJECT_ENVIRONMENT -ErrorAction SilentlyContinue
                }
                else {
                    $env:UV_PROJECT_ENVIRONMENT = $previousEnvironment
                }
            }
        }
        else {
            $runArgs = @(
                "run", "ss", "run",
                "--driver", $driver,
                "--llm", $Llm,
                "--run", $runDir,
                "--force"
            )
            Invoke-Checked "run $driver $index" { & uv @runArgs }
        }

        Invoke-Checked "assemble $driver run $index" {
            & uv run ss assemble --run $runDir
        }
    }
}

Invoke-Checked "compare" {
    & uv run ss compare --root $Root --out "reports/comparison.md" --json-out "reports/comparison.json"
}
