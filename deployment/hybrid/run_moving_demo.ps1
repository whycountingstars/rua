param([int]$Repeats = 3, [switch]$Open)
$ErrorActionPreference = 'Stop'
$taskProject = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..'))
$taskPython = Join-Path $taskProject '.venv/Scripts/python.exe'
$taskRun = Join-Path $taskProject ('runs/A_moving_sim_' + (Get-Date -Format 'yyyyMMdd_HHmmss_fff'))
& $taskPython (Join-Path $PSScriptRoot 'moving_replay_demo.py') --out $taskRun --repeats $Repeats
if ($LASTEXITCODE -ne 0) { throw 'Simulation failed; see report.json in the new run directory.' }
& $taskPython (Join-Path $PSScriptRoot 'summarize_moving_demo.py') $taskRun
if ($LASTEXITCODE -ne 0) { throw 'Result viewer generation failed.' }
Write-Output (Join-Path $taskRun 'index.html')
if ($Open) { Start-Process (Join-Path $taskRun 'index.html') -WindowStyle Hidden }
