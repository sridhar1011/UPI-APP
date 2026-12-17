param(
    [string]$BackupDir = ".\backups",
    [int]$RetentionDays = 14,
    [string]$ContainerName = "upi_payment_platform-db-1",
    [string]$DbUser = "upipay",
    [string]$DbName = "upipay"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$timestamp = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ")
$outFile = Join-Path $BackupDir "upipay_$timestamp.sql.gz"

Write-Host "Creating PostgreSQL SQL backup via Docker container '$ContainerName'..."
$rawSql = docker exec $ContainerName pg_dump -U $DbUser -d $DbName --clean --if-exists
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed with exit code $LASTEXITCODE"
}

$bytes = [System.Text.Encoding]::UTF8.GetBytes(($rawSql -join "`n"))
$fs = [System.IO.File]::Create($outFile)
$gz = New-Object System.IO.Compression.GZipStream($fs, [System.IO.Compression.CompressionMode]::Compress)
$gz.Write($bytes, 0, $bytes.Length)
$gz.Close()
$fs.Close()

Write-Host "Backup created: $outFile"

Get-ChildItem -Path $BackupDir -Filter "upipay_*.sql.gz" |
    Where-Object { $_.LastWriteTimeUtc -lt (Get-Date).ToUniversalTime().AddDays(-$RetentionDays) } |
    Remove-Item -Force
