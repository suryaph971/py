# Run once in PowerShell: schedules the team pipeline daily on Windows.
#   .\schedule_windows.ps1            -> daily at 09:00
#   .\schedule_windows.ps1 -Time 18:30
# Remove later with: schtasks /Delete /TN YouTubeTeam /F
param([string]$Time = "09:00")
$py = (Get-Command python).Source
$script = Join-Path $PSScriptRoot "tools\automate.py"
if (-not $env:YT_API_KEY) { Write-Warning "YT_API_KEY is not set for your user. Run: setx YT_API_KEY ""your-key"" and open a new window." }
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$script`"" -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
Register-ScheduledTask -TaskName "YouTubeTeam" -Action $action -Trigger $trigger -Force `
  -Description "YouTube team: research, report, cut Shorts, standup" | Out-Null
Write-Host "Scheduled 'YouTubeTeam' daily at $Time. Logs: $PSScriptRoot\data\logs"
