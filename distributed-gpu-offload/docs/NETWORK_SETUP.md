# Network Configuration Guide (Task 1)

The client laptop and the GPU worker talk over plain TCP (default port **5050**).
Use either a **direct CAT6 cable** (fastest, lowest latency) or a **dedicated Wi-Fi/LAN subnet**.

| Node   | Role                | Static IP     | Subnet mask   | Gateway |
|--------|---------------------|---------------|---------------|---------|
| Server | GPU worker (daemon) | `192.168.1.1` | `255.255.255.0` | *(blank)* |
| Client | Laptop (GUI)        | `192.168.1.2` | `255.255.255.0` | *(blank)* |

Leave the gateway/DNS empty for a direct cable - no router is involved. Modern NICs auto-negotiate
(Auto-MDI/MDI-X), so a normal CAT5e/CAT6 patch cable works; no crossover cable is needed.

## Windows 10/11

GUI: *Settings -> Network & Internet -> Ethernet -> IP assignment -> Edit -> Manual -> IPv4 on*, enter the IP and mask.

Or from an **Administrator** PowerShell (replace `Ethernet` with your adapter name from `Get-NetAdapter`):

```powershell
netsh interface ip set address name="Ethernet" static 192.168.1.1 255.255.255.0   # server
netsh interface ip set address name="Ethernet" static 192.168.1.2 255.255.255.0   # client
```

Allow the daemon through the firewall (server only):

```powershell
netsh advfirewall firewall add rule name="Offload Worker" dir=in action=allow protocol=TCP localport=5050
```

> If the cable network is classified as *Public*, Windows blocks pings. Set it to *Private* or add
> `netsh advfirewall firewall add rule name="ICMP" protocol=icmpv4:8,any dir=in action=allow`.

## Linux (Ubuntu / Debian)

NetworkManager:

```bash
nmcli con show                                    # find the wired connection name
sudo nmcli con mod "Wired connection 1" ipv4.method manual ipv4.addresses 192.168.1.1/24
sudo nmcli con up "Wired connection 1"
```

Temporary (until reboot): `sudo ip addr add 192.168.1.1/24 dev eth0 && sudo ip link set eth0 up`

Firewall: `sudo ufw allow 5050/tcp`

## macOS

*System Settings -> Network -> Ethernet -> Details -> TCP/IP -> Configure IPv4: Manually*.

## Wi-Fi alternative

Put both machines on the same SSID (ideally a 5 GHz network or a phone hotspot dedicated to the test).
Either set static IPs in the same /24 as above, or reserve the worker's address in the router (DHCP reservation)
and type that IP into the client. Expect ~30-150 MB/s on good 5 GHz Wi-Fi vs ~110 MB/s on gigabit Ethernet.

## Verify the link

```bash
ping 192.168.1.1                         # from the client: expect <1 ms on a direct cable
# Windows:  Test-NetConnection 192.168.1.1 -Port 5050
# Linux/mac: nc -vz 192.168.1.1 5050
python client/cli.py ping --host 192.168.1.1 --token <secret>   # full handshake + latency check
```

## Troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| `connection refused` | Daemon not running, wrong port, or firewall blocking TCP 5050 |
| `timed out` | Wrong IP / different subnet / cable unplugged / ICMP+TCP blocked by Public-profile firewall |
| Ping works, daemon unreachable | Server bound to `127.0.0.1` - start it with `--host 0.0.0.0` |
| Slow transfers (< 20 MB/s on a cable) | Link negotiated 100 Mbit - try another cable/port; check with `ethtool eth0` or adapter status |
| `worker rejected the connection: invalid access token` | `--token` on the server and the token field in the GUI differ |
