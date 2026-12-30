# Asks for your API keys, then starts the app in Docker and opens it.
# The keys are passed to the running app only. They are never written to a file.
Set-Location $PSScriptRoot

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Docker isn't running. Open Docker Desktop, wait until it's ready, and run this again."
    exit 1
}

function Read-Key($label) {
    $secure = Read-Host "$label API key (press Enter to skip)" -AsSecureString
    return [System.Net.NetworkCredential]::new("", $secure).Password.Trim()
}

Write-Host "Paste a key for at least one service. It shows as stars."
$env:ANTHROPIC_API_KEY = Read-Key "Claude"
$env:OPENAI_API_KEY = Read-Key "OpenAI"
if (-not $env:ANTHROPIC_API_KEY -and -not $env:OPENAI_API_KEY) {
    Write-Host "No key entered. You can still open past reviews."
}

Write-Host "Starting. The first time takes several minutes."
docker compose up -d --build --wait
$started = $LASTEXITCODE -eq 0
Remove-Item Env:ANTHROPIC_API_KEY, Env:OPENAI_API_KEY -ErrorAction SilentlyContinue
if (-not $started) {
    Write-Host "It didn't start. The messages above say why."
    exit 1
}

Start-Process "http://localhost:3000"
Write-Host "Open at http://localhost:3000. To stop it, run: docker compose down"
