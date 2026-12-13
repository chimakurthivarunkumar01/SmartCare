param(
    [Parameter(Mandatory=$true)]
    [string]$BackupFile,
    [string]$DatabaseName = "smartcare",
    [string]$DatabaseUser = "smartcare"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $BackupFile)) {
    throw "Backup file not found: $BackupFile"
}
$resolved = (Resolve-Path $BackupFile).Path
Write-Host "Restoring $resolved into Docker PostgreSQL database '$DatabaseName'."
docker compose cp $resolved db:/tmp/smartcare-restore.dump
if ($LASTEXITCODE -ne 0) {
    throw "Could not copy the backup into the database container"
}
docker compose exec db pg_restore --clean --if-exists -U $DatabaseUser -d $DatabaseName /tmp/smartcare-restore.dump
if ($LASTEXITCODE -ne 0) {
    throw "PostgreSQL restore failed"
}
