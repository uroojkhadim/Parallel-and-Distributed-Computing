# Run this script as Administrator on Windows to allow LANShare over Ethernet / Wi-Fi
$UdpPort = 50000
$TcpPort = 5000
$MobilePort = 8000

Write-Host "Configuring Windows Firewall rules for LANShare..."

$Rules = @(
    @{ Name = "LANShare Discovery (UDP 50000)"; Port = $UdpPort; Protocol = "UDP" },
    @{ Name = "LANShare Direct Transfer (TCP 5000)"; Port = $TcpPort; Protocol = "TCP" },
    @{ Name = "LANShare Mobile Web Share (TCP 8000)"; Port = $MobilePort; Protocol = "TCP" }
)

foreach ($rule in $Rules) {
    Remove-NetFirewallRule -DisplayName $rule.Name -ErrorAction SilentlyContinue
    New-NetFirewallRule -DisplayName $rule.Name `
                        -Direction Inbound `
                        -LocalPort $rule.Port `
                        -Protocol $rule.Protocol `
                        -Action Allow `
                        -Profile Any | Out-Null
    Write-Host "Added rule: $($rule.Name)"
}

Write-Host "Firewall rules added successfully. Restart LANShare if needed."
