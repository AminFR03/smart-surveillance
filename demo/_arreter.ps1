# Arrete les programmes de la demo lances depuis C:\smart-surveillance (et seulement eux).
# Utilise par arreter-demo.bat.
$motifs = 'uvicorn alerts_api|run_hub\.py|mqtt_monitor\.py|simulation\\main\.py|simulation\\node\.py|vite'
$projet = 'smart-surveillance'
$procs = Get-CimInstance Win32_Process -Filter "Name='python.exe' or Name='node.exe'" |
    Where-Object {
        $_.CommandLine -match $motifs -and
        (($_.CommandLine -like "*$projet*") -or ($_.ExecutablePath -like "*$projet*"))
    }
if (-not $procs) {
    Write-Host '  rien a arreter'
}
foreach ($p in $procs) {
    Write-Host ('  arret : PID ' + $p.ProcessId + '  ' + $p.Name)
    if (-not $env:DEMO_DRYRUN) {
        taskkill /PID $p.ProcessId /T /F *> $null
    }
}
