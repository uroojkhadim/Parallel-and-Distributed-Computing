"""Windows Firewall helper.

Rules are created only when the user presses the button: the script never
disables the firewall and the OS shows its own elevation (UAC) prompt.
"""

from __future__ import annotations

import logging
import os
import subprocess

log = logging.getLogger("gpushare.firewall")


def _run_elevated_netsh(arguments: str) -> tuple[bool, str]:
    command = (
        f"$p = Start-Process -FilePath netsh -ArgumentList '{arguments}' "
        "-Verb RunAs -Wait -PassThru; exit $p.ExitCode"
    )
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=180,
        )
    except FileNotFoundError:
        return False, "PowerShell is not available on this computer."
    except subprocess.TimeoutExpired:
        return False, "The elevation prompt timed out."
    if completed.returncode == 0:
        return True, "Firewall rule added."
    message = (completed.stderr or completed.stdout or "").strip()
    if not message:
        message = "The rule could not be added (elevation was cancelled or refused)."
    return False, message


def add_firewall_rules(port: int, discovery_port: int) -> tuple[bool, str]:
    """Allow inbound TCP (API) and UDP (discovery) for private networks."""
    if os.name != "nt":
        return False, "Firewall automation is only available on Windows."
    results = []
    rules = [
        (
            "GPUShare Server",
            f"advfirewall firewall add rule name=\"GPUShare Server\" dir=in action=allow "
            f"protocol=TCP localport={port} profile=private,domain",
        ),
        (
            "GPUShare Discovery",
            f"advfirewall firewall add rule name=\"GPUShare Discovery\" dir=in action=allow "
            f"protocol=UDP localport={discovery_port} profile=private,domain",
        ),
    ]
    for name, arguments in rules:
        ok, message = _run_elevated_netsh(arguments)
        results.append((name, ok, message))
    failed = [f"{name}: {message}" for name, ok, message in results if not ok]
    if failed:
        log.warning("firewall rules failed: %s", failed)
        return False, "Some rules failed:\n" + "\n".join(failed)
    log.info("firewall rules created for TCP %s and UDP %s", port, discovery_port)
    return True, (
        f"Firewall rules created for TCP {port} (API) and UDP {discovery_port} (discovery) "
        "on private and domain networks."
    )
