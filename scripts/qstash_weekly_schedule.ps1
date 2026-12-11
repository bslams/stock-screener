# Creates (or updates) the Upstash QStash schedules that start the weekly workflows
# through GitHub's workflow_dispatch API. QStash US region. One schedule per job:
#   video (weekly recap long video, .github/workflows/weekly_video.yml):  every Sunday at 12:15 Thailand time
#   stats (weekly post stats email, .github/workflows/stats_report.yml):  every Monday at 09:00 Thailand time
#
# Run from PowerShell:
#   .\scripts\qstash_weekly_schedule.ps1                  # both schedules
#   .\scripts\qstash_weekly_schedule.ps1 -Job video       # the weekly recap video only
#   .\scripts\qstash_weekly_schedule.ps1 -Job stats       # the stats email only
#   .\scripts\qstash_weekly_schedule.ps1 -Job video -Cron "CRON_TZ=Asia/Bangkok 0 14 * * 0"   # another time
# It asks for two tokens (nothing is saved):
#   - QStash token: Upstash console -> QStash -> (US region) -> QSTASH_TOKEN
#   - GitHub token: a fine-grained personal access token for bslams/stock-screener
#     with "Actions: Read and write" (the same kind your other schedules use)
# Or set $env:QSTASH_TOKEN / $env:GITHUB_DISPATCH_TOKEN first to skip the questions.
#
# Running it again replaces the same job's schedule (a fixed schedule id per job), so it
# is safe to rerun after changing the time.
# Why Sunday 12:15 for the video: the economic calendar feed (Forex Factory) only shows the
# coming week from Sunday 00:00 New York time (12:00 Thailand time in winter, 11:00 in summer).
# It is also before the 15:00 YouTube quota reset.

param(
    [ValidateSet("all", "video", "stats")]
    [string]$Job = "all",
    [string]$Cron = "",                                   # empty: each job's default below (only with one -Job)
    [string]$Repo = "bslams/stock-screener",
    [string]$Ref = "main",
    [string]$QStashUrl = "https://qstash-us-east-1.upstash.io"
)

$ErrorActionPreference = "Stop"

$jobs = [ordered]@{
    video = @{ Workflow = "weekly_video.yml"; Cron = "CRON_TZ=Asia/Bangkok 15 12 * * 0"; Id = "weekly-video" }  # Sunday 12:15
    stats = @{ Workflow = "stats_report.yml"; Cron = "CRON_TZ=Asia/Bangkok 0 9 * * 1";  Id = "stats-report-weekly" }   # Monday 09:00
}
$todo = if ($Job -eq "all") { @($jobs.Keys) } else { @($Job) }
if ($Cron -and $todo.Count -gt 1) {
    throw "-Cron needs one -Job (video or stats): the two jobs run at different times"
}

function Read-Token([string]$Name, [string]$Prompt) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ($value) { return $value }
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    return [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}

$qstashToken = Read-Token "QSTASH_TOKEN" "QStash token (US region)"
$githubToken = Read-Token "GITHUB_DISPATCH_TOKEN" "GitHub token (Actions: read and write)"

foreach ($name in $todo) {
    $j = $jobs[$name]
    $cronLine = if ($Cron) { $Cron } else { $j.Cron }
    $destination = "https://api.github.com/repos/$Repo/actions/workflows/$($j.Workflow)/dispatches"
    $headers = @{
        "Authorization"                        = "Bearer $qstashToken"
        "Upstash-Cron"                         = $cronLine
        "Upstash-Schedule-Id"                  = $j.Id
        "Upstash-Method"                       = "POST"
        "Upstash-Retries"                      = "2"
        # forwarded to GitHub with the call
        "Upstash-Forward-Authorization"        = "Bearer $githubToken"
        "Upstash-Forward-Accept"               = "application/vnd.github+json"
        "Upstash-Forward-X-GitHub-Api-Version" = "2022-11-28"
        "Upstash-Forward-User-Agent"           = "qstash-weekly-schedule"
    }
    # no inputs: each workflow's defaults (the videos: all their DESTINATIONS; the stats: 7 days)
    $body = @{ ref = $Ref } | ConvertTo-Json -Compress

    $created = Invoke-RestMethod -Method Post -Uri "$QStashUrl/v2/schedules/$destination" -Headers $headers `
        -Body $body -ContentType "application/json"
    Write-Host "Schedule saved: $($created.scheduleId) ($name -> $($j.Workflow))"

    # show it back, to check the cron, the destination and the body
    $check = Invoke-RestMethod -Method Get -Uri "$QStashUrl/v2/schedules/$($j.Id)" `
        -Headers @{ "Authorization" = "Bearer $qstashToken" }
    Write-Host "  cron:        $($check.cron)"
    Write-Host "  destination: $($check.destination)"
    Write-Host "  method:      $($check.method)"
    Write-Host "  body:        $body"
}
