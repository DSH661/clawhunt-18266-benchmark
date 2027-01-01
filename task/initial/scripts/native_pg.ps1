# Helper to start a local PostgreSQL 16 cluster for native reproduction (Windows PowerShell).
# Usage: $env:PGBIN="C:\...\pgsql\bin"; $env:PGDATA="C:\...\pgdata"; $env:PORT="54330"; .\scripts\native_pg.ps1
# NOTE: the authoring host already runs a persistent PG 16.10 at 127.0.0.1:54330; this helper is for fresh machines.
param(
  [string]$PGBin = $env:PGBIN,
  [string]$PGData = $env:PGDATA,
  [int]$Port = 54330
)
if (-not $PGBin) { throw "set PGBIN to the PostgreSQL 16 bin directory" }
if (-not $PGData) { throw "set PGDATA to the data directory to create/use" }
if (-not (Test-Path (Join-Path $PGData "PG_VERSION"))) {
  & (Join-Path $PGBin "initdb.exe") -D $PGData -U postgres -A trust --encoding=UTF8
}
& (Join-Path $PGBin "pg_ctl.exe") -D $PGData -l (Join-Path $PGData "server.log") -o "-p $Port -c listen_addresses=127.0.0.1 -c log_statement=all" start
& (Join-Path $PGBin "pg_isready.exe") -h 127.0.0.1 -p $Port -U postgres
