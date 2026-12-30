# Asks for your Claude API key, then opens the code review page.
# The key is kept in memory for this run only and is never saved to disk.
Set-Location $PSScriptRoot
Write-Host ""
Write-Host "Paste your Claude API key here and press Enter. It shows as stars."
$secure = Read-Host "API key" -AsSecureString
$key = [System.Net.NetworkCredential]::new("", $secure).Password.Trim()
if (-not $key.StartsWith("sk-ant-") -or $key.Contains("...")) {
    Write-Host "That isn't a full key. It should be long and start with sk-ant-. Run this again."
    exit 1
}
$env:ANTHROPIC_API_KEY = $key
try {
    & "$PSScriptRoot\.venv\Scripts\codereview.exe" serve
} finally {
    Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
}
