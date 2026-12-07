# 3-PC Lab Network & Firewall Setup Guide

## LAN IP Configuration

Assign static IP addresses to the 3 lab computers on the same router subnet:

| Machine Role | Suggested IP Address | Operating System |
|---|---|---|
| **Coordinator / Master Server** | `192.168.1.100` | Windows / Linux |
| **Worker Node 1 (PC-01)** | `192.168.1.101` | Windows / Linux |
| **Worker Node 2 (PC-02)** | `192.168.1.102` | Windows / Linux |
| **Worker Node 3 (PC-03)** | `192.168.1.103` | Windows / Linux |

## Firewall Rule Configuration

### Windows Firewall (Coordinator Machine)
Run PowerShell as Administrator on the Coordinator machine:
```powershell
New-NetFirewallRule -DisplayName "Distributed ML Lab HTTP" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
New-NetFirewallRule -DisplayName "Distributed ML Lab TCP Socket" -Direction Inbound -LocalPort 5000 -Protocol TCP -Action Allow
```

### Verification
From any worker PC, verify network reachability:
```bash
ping 192.168.1.100
curl http://192.168.1.100:8000/api/health
```
