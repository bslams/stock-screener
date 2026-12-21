# Creates (or updates) the Upstash QStash schedule that starts the 52-week movers workflow
# (.github/workflows/movers_52w_post.yml: the post on Facebook / Threads / Instagram, then the
# Reel / Story / TikTok / YouTube Short / Instagram Reel and Story) through GitHub's workflow_dispatch API. QStash US region.
#   every Saturday at 14:00 Thailand time (the week to Friday's US close)
#
# Run from PowerShell:
#   .\scripts\qstash_movers_52w_schedule.ps1
#   .\scripts\qstash_movers_52w_schedule.ps1 -Cron "CRON_TZ=Asia/Bangkok 30 13 * * 6"   # another time
# It asks for two tokens (nothing is saved):
#   - QStash token: Upstash console -> QStash -> (US region) -> QSTASH_TOKEN
#   - GitHub token: a fine-grained personal access token for bslams/stock-screener
#     with "Actions: Read and write" (the same kind your other schedules use)
# Or set $env:QSTASH_TOKEN / $env:GITHUB_DISPATCH_TOKEN first to skip the questions.
#
# Running it again replaces the schedule (a fixed schedule id), so it is safe to rerun
# after changing the time.

param(
    [string]$Cron = "CRON_TZ=Asia/Bangkok 0 14 * * 6",  # Saturday 14:00
    [string]$Repo = "bslams/stock-screener",
    [string]$Workflow = "movers_52w_post.yml",
    [string]$Ref = "main",
    [string]$ScheduleId = "movers-52w-post",
    [string]$QStashUrl = "https://qstash-us-east-1.upstash.io"
)

$ErrorActionPreference = "Stop"

function Read-Token([string]$Name, [string]$Prompt) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ($value) { return $value }
    $secure = Read-Host -Prompt $Prompt -AsSecureString
    return [Runtime.InteropServices.Marshal]::PtrToStringAuto(
        [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
}

$qstashToken = Read-Token "QSTASH_TOKEN" "QStash token (US region)"
$githubToken = Read-Token "GITHUB_DISPATCH_TOKEN" "GitHub token (Actions: read and write)"

$destination = "https://api.github.com/repos/$Repo/actions/workflows/$Workflow/dispatches"
$headers = @{
    "Authorization"                        = "Bearer $qstashToken"
    "Upstash-Cron"                         = $Cron
    "Upstash-Schedule-Id"                  = $ScheduleId
    "Upstash-Method"                       = "POST"
    "Upstash-Retries"                      = "2"
    # forwarded to GitHub with the call
    "Upstash-Forward-Authorization"        = "Bearer $githubToken"
    "Upstash-Forward-Accept"               = "application/vnd.github+json"
    "Upstash-Forward-X-GitHub-Api-Version" = "2022-11-28"
    "Upstash-Forward-User-Agent"           = "qstash-movers-52w-schedule"
}
# no inputs: the workflow's defaults (output=all: the post and the video, not a dry run)
$body = @{ ref = $Ref } | ConvertTo-Json -Compress

$created = Invoke-RestMethod -Method Post -Uri "$QStashUrl/v2/schedules/$destination" -Headers $headers `
    -Body $body -ContentType "application/json"
Write-Host "Schedule saved: $($created.scheduleId) (-> $Workflow)"

# show it back, to check the cron, the destination and the body
$check = Invoke-RestMethod -Method Get -Uri "$QStashUrl/v2/schedules/$ScheduleId" `
    -Headers @{ "Authorization" = "Bearer $qstashToken" }
Write-Host "  cron:        $($check.cron)"
Write-Host "  destination: $($check.destination)"
Write-Host "  method:      $($check.method)"
Write-Host "  body:        $body"
