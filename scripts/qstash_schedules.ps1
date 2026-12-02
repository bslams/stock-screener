<#
.SYNOPSIS
  Create (or update) the QStash schedules that start the Health Check, the
  Earnings Preview and the Quote Post workflows.

.DESCRIPTION
  Each schedule calls GitHub's workflow_dispatch API for one workflow on main:
    health_post.yml    Monday 08:00 Thai time
    earnings_post.yml  Monday to Friday, every hour 09:00-15:00 Thai time
    quote_post.yml     Saturday 19:00 Thai time
  -Only creates / updates just the given workflows' schedules.
  The schedules have fixed ids, so running this again updates them; it never adds
  duplicates. First it lists what is scheduled now (ids, cron, workflow; no tokens),
  and stops before creating anything when QStash's limit (10 on the free plan)
  would be passed.

  Push the workflows to main first: GitHub only starts a workflow that is on the
  default branch.

  Needs two tokens, from environment variables or typed when asked (hidden):
    QSTASH_TOKEN           Upstash console -> QStash -> the QSTASH_TOKEN of your account
    GITHUB_DISPATCH_TOKEN  a GitHub token that can start workflows in the repo: a
                           fine-grained token with "Actions: Read and write" on it
                           (the same kind your other QStash schedules use)

.EXAMPLE
  ./scripts/qstash_schedules.ps1             # list, then create / update the two schedules
.EXAMPLE
  ./scripts/qstash_schedules.ps1 -ListOnly   # only list what is scheduled now
.EXAMPLE
  ./scripts/qstash_schedules.ps1 -QStashUrl https://qstash-us-east-1.upstash.io   # the account's region
.EXAMPLE
  ./scripts/qstash_schedules.ps1 -QStashUrl https://qstash-us-east-1.upstash.io -Only quote_post.yml
#>
param(
    [switch]$ListOnly,
    # only these workflows' schedules (e.g. quote_post.yml); empty: all of them
    [string[]]$Only = @(),
    [string]$Repo = "bslams/stock-screener",
    [string]$Ref = "main",
    # your account's QStash URL (the console's QSTASH_URL); empty: $env:QSTASH_URL, else
    # the regions below are tried until one knows the account
    [string]$QStashUrl = ""
)
$ErrorActionPreference = "Stop"
$Regions = @("https://qstash.upstash.io", "https://qstash-us-east-1.upstash.io", "https://qstash-eu-central-1.upstash.io")

function Get-Token([string]$Name, [string]$Prompt) {
    $value = [Environment]::GetEnvironmentVariable($Name)
    if ($value) { return $value }
    $secure = Read-Host -AsSecureString $Prompt
    $ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }
}

$qstash = Get-Token "QSTASH_TOKEN" "QStash token (QSTASH_TOKEN)"
$auth = @{ Authorization = "Bearer $qstash" }

# The account's region: the given URL, else the first one that knows the account
if (-not $QStashUrl) { $QStashUrl = $env:QSTASH_URL }
$tries = if ($QStashUrl) { @($QStashUrl.TrimEnd("/")) } else { $Regions }
$existing = $null
foreach ($url in $tries) {
    try {
        $existing = @(Invoke-RestMethod -Uri "$url/v2/schedules" -Headers $auth)
        $QStashUrl = $url
        break
    } catch {
        $msg = "$($_.ErrorDetails.Message) $($_.Exception.Message)"
        if ($msg -notmatch "not found in this region" -or $url -eq $tries[-1]) { throw }
        Write-Host "  $url : not this account's region; trying the next one"
    }
}
Write-Host "QStash: $QStashUrl"

# What is scheduled now (the destination shortened to the workflow's file name)
Write-Host "Scheduled now in QStash ($($existing.Count)):"
$existing | Sort-Object { $_.destination } | ForEach-Object {
    $what = $_.destination -replace '^https://api\.github\.com/repos/[^/]+/[^/]+/actions/workflows/', ''
    Write-Host ("  {0,-34} {1,-38} {2}{3}" -f $_.scheduleId, $_.cron, ($what -replace '/dispatches$', ''),
        $(if ($_.isPaused) { "  (paused)" } else { "" }))
}
if ($ListOnly) { return }

$github = Get-Token "GITHUB_DISPATCH_TOKEN" "GitHub token that can start workflows (GITHUB_DISPATCH_TOKEN)"

$schedules = @(
    @{ Id = "stock-screener-health-post"; Workflow = "health_post.yml"; Cron = "CRON_TZ=Asia/Bangkok 0 8 * * 1" },
    @{ Id = "stock-screener-earnings-post"; Workflow = "earnings_post.yml"; Cron = "CRON_TZ=Asia/Bangkok 0 9-15 * * 1-5" },
    @{ Id = "stock-screener-quote-post"; Workflow = "quote_post.yml"; Cron = "CRON_TZ=Asia/Bangkok 0 19 * * 6" }
)
if ($Only) {
    $schedules = @($schedules | Where-Object { $_.Workflow -in $Only })
    if (-not $schedules) { throw "No schedule for: $($Only -join ', ')" }
}
# QStash's free plan allows 10 schedules; these count once even when they exist already
$ids = $schedules | ForEach-Object { $_.Id }
$others = @($existing | Where-Object { $_.scheduleId -notin $ids }).Count
if ($others + $schedules.Count -gt 10) {
    Write-Host ("QStash's free plan allows 10 schedules: {0} others + these {1} is {2}. Delete {3} you don't use" -f `
        $others, $schedules.Count, ($others + $schedules.Count), ($others + $schedules.Count - 10)) `
        "(Upstash console -> QStash -> Schedules), then run this again." -ForegroundColor Yellow
    return
}
$body = @{ ref = $Ref } | ConvertTo-Json -Compress   # no inputs: each workflow's defaults

foreach ($s in $schedules) {
    $destination = "https://api.github.com/repos/$Repo/actions/workflows/$($s.Workflow)/dispatches"
    $headers = $auth + @{
        "Upstash-Schedule-Id"                  = $s.Id        # the same id again: an update, not a second schedule
        "Upstash-Cron"                         = $s.Cron
        "Upstash-Method"                       = "POST"
        "Upstash-Forward-Authorization"        = "Bearer $github"
        "Upstash-Forward-Accept"               = "application/vnd.github+json"
        "Upstash-Forward-X-GitHub-Api-Version" = "2022-11-28"
        "Upstash-Forward-User-Agent"           = "qstash-stock-screener"
    }
    $result = Invoke-RestMethod -Method Post -Uri "$QStashUrl/v2/schedules/$destination" -Headers $headers `
        -ContentType "application/json" -Body $body
    Write-Host ("Scheduled {0}: {1} -> {2}" -f $result.scheduleId, $s.Cron, $s.Workflow)
}
Write-Host "Done. Check them in the Upstash console (QStash -> Schedules)."
