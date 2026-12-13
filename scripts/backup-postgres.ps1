param(
    [string]$OutputDirectory = ".\backups",
    [string]$DatabaseHost = "localhost",
    [string]$DatabasePort = "5432",
    [string]$DatabaseName = "smartcare",
    [string]$DatabaseUser = "smartcare"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$output = Join-Path $OutputDirectory "smartcare-$timestamp.dump"
docker compose exec -T db pg_dump -Fc -U $DatabaseUser -d $DatabaseName > $output
Write-Host "Backup created: $output"
