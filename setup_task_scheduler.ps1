# PowerShell script to register Windows Task Scheduler job for Gmail Automatic Email Saving
# Run this script as Administrator in PowerShell:
# powershell -ExecutionPolicy Bypass -File .\setup_task_scheduler.ps1

$TaskName = "GmailAutomaticEmailSaver"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BatPath = Join-Path $ScriptDir "run_email_saving.bat"

if (-not (Test-Path -LiteralPath $BatPath)) {
    Write-Host "ERROR: Batch script not found at '$BatPath'." -ForegroundColor Red
    exit 1
}

Write-Host "Registering Windows Task: $TaskName"
Write-Host "Target script: $BatPath"

# Action to execute
$Action = New-ScheduledTaskAction -Execute $BatPath -WorkingDirectory $ScriptDir

# Trigger: Start in 1 minute, repeat every 1 hour indefinitely
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Hours 1)

# Settings: Allow on demand, battery-friendly, start if missed, prevent overlapping runs.
# Note: Without -Principal, the task runs in the current user's interactive session
# ("Run only when user is logged on"), which preserves access to network shares and mapped drives.
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew

# Register task (replaces if existing)
try {
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force -ErrorAction Stop | Out-Null
    Write-Host "SUCCESS: Task '$TaskName' has been created and will run every 1 hour." -ForegroundColor Green
    Write-Host "You can inspect it in Windows Task Scheduler (taskschd.msc)."
} catch {
    Write-Host "ERROR registering task: $_" -ForegroundColor Red
    Write-Host "Try opening PowerShell as Administrator."
    exit 1
}
