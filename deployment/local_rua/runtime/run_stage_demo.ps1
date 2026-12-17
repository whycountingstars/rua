param([string]$Out = '')
$ErrorActionPreference = 'Stop'
$stageProject = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../..'))
$stagePython = Join-Path $stageProject '.venv/Scripts/python.exe'
$stageArgs = @((Join-Path $PSScriptRoot 'run_stage_demo.py'))
if ($Out) { $stageArgs += @('--out', $Out) }
& $stagePython @stageArgs
if ($LASTEXITCODE -ne 0) { throw 'Stage demo failed; inspect the run logs and report.json.' }
