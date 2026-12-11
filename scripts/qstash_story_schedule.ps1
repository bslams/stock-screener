# Creates (or updates) the Upstash QStash schedule that starts the weekly story
# video workflow (.github/workflows/story_post.yml) through GitHub's
# workflow_dispatch API. QStash US region. One schedule per series:
#   investor (legendary investors):    every Monday at 11:30 Thailand time
#   crash   (market crash stories):     every Saturday at 11:30 Thailand time
#   company (company rise and fall):    every Wednesday at 11:30 Thailand time
#
# Run from PowerShell:
#   .\scripts\qstash_story_schedule.ps1                    # the crash series (Saturday 11:30)
#   .\scripts\qstash_story_schedule.ps1 -Series company    # the company series (Wednesday 11:30)
#   .\scripts\qstash_story_schedule.ps1 -Series investor   # the investor series (Monday 11:30)
#   .\scripts\qstash_story_schedule.ps1 -Series company -Cron "CRON_TZ=Asia/Bangkok 0 10 * * 3"   # another time
# It asks for two tokens (nothing is saved):
#   - QStash token: Upstash console -> QStash -> (US region) -> QSTASH_TOKEN
#   - GitHub token: a fine-grained personal access token for bslams/stock-screener
#     with "Actions: Read and write" (the same kind your other schedules use)
# Or set $env:QSTASH_TOKEN / $env:GITHUB_DISPATCH_TOKEN first to skip the questions.
#
# Running it again replaces the same series' schedule (a fixed schedule id per
# series), so it is safe to rerun after changing the time.

param(
    [ValidateSet("crash", "company", "investor")]
    [string]$Series = "crash",
    [string]$Cron = "",                                   # empty: the series' default below
    [string]$Repo = "bslams/stock-screener",
    [string]$Workflow = "story_post.yml",
    [string]$Ref = "main",
    [string]$QStashUrl = "https://qstash-us-east-1.upstash.io"
)

$ErrorActionPreference = "Stop"

$defaults = @{
    crash   = @{ Cron = "CRON_TZ=Asia/Bangkok 30 11 * * 6"; Id = "story-post-weekly" }     # Saturday 11:30
    company = @{ Cron = "CRON_TZ=Asia/Bangkok 30 11 * * 3"; Id = "company-story-weekly" }  # Wednesday 11:30
    investor = @{ Cron = "CRON_TZ=Asia/Bangkok 30 11 * * 1"; Id = "investor-story-weekly" } # Monday 11:30
}
if (-not $Cron) { $Cron = $defaults[$Series].Cron }
$scheduleId = $defaults[$Series].Id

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
    "Upstash-Schedule-Id"                  = $scheduleId
    "Upstash-Method"                       = "POST"
    "Upstash-Retries"                      = "2"
    # forwarded to GitHub with the call
    "Upstash-Forward-Authorization"        = "Bearer $githubToken"
    "Upstash-Forward-Accept"               = "application/vnd.github+json"
    "Upstash-Forward-X-GitHub-Api-Version" = "2022-11-28"
    "Upstash-Forward-User-Agent"           = "qstash-story-schedule"
}
# the series; no other inputs: the next story not up yet, all STORY_DESTINATIONS
$body = @{ ref = $Ref; inputs = @{ series = $Series } } | ConvertTo-Json -Compress

$created = Invoke-RestMethod -Method Post -Uri "$QStashUrl/v2/schedules/$destination" -Headers $headers -Body $body `
    -ContentType "application/json"
Write-Host "Schedule saved: $($created.scheduleId) ($Series series)"

# show it back, to check the cron, the destination and the body
$check = Invoke-RestMethod -Method Get -Uri "$QStashUrl/v2/schedules/$scheduleId" `
    -Headers @{ "Authorization" = "Bearer $qstashToken" }
Write-Host "  cron:        $($check.cron)"
Write-Host "  destination: $($check.destination)"
Write-Host "  method:      $($check.method)"
Write-Host "  body:        $body"
