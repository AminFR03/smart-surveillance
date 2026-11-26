# Affiche l'adresse IPv4 de ce PC sur le reseau (celle qui a une passerelle : Wi-Fi ou cable).
# Utilise par demo-pc1-3pc.bat. N'affiche rien si le PC n'est pas connecte.
$config = Get-NetIPConfiguration -ErrorAction SilentlyContinue |
    Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
    Select-Object -First 1
if ($config) {
    Write-Output ($config.IPv4Address | Select-Object -First 1).IPAddress
}
