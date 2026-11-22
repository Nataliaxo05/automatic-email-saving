# PowerShell script to register Windows Task Scheduler job for Gmail Automatic Email Saving
# Run this script as Administrator in PowerShell:
# powershell -ExecutionPolicy Bypass -File .\setup_task_scheduler.ps1

$TaskName = "GmailAutomaticEmailSaver"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BatPath = Join-Path $ScriptDir "run_email_saving.bat"

Write-Host "Registering Windows Task: $TaskName"
Write-Host "Target script: $BatPath"

# Action to execute
$Action = New-ScheduledTaskAction -Execute $BatPath -WorkingDirectory $ScriptDir

# Trigger: Start now, repeat every 1 hour indefinitely
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Hours 1)

# Settings: Allow on demand, run whether user is logged on or not
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

# Register task (replaces if existing)
try {
    Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Force
    Write-Host "SUCCESS: Task '$TaskName' has been created and will run every 1 hour." -ForegroundColor Green
    Write-Host "You can inspect it in Windows Task Scheduler (taskschd.msc)."
} catch {
    Write-Host "ERROR registering task: $_" -ForegroundColor Red
    Write-Host "Try opening PowerShell as Administrator."
}
