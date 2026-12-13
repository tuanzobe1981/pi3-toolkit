"""Host-side fixed probe prototype. Never run this on the Actions guest."""
import subprocess
import sys

COMMAND = ("cat /proc/device-tree/model && echo && uname -sr && "
           "systemctl is-active ssh pi3ui.service erp-ssh-linux-tunnel.service && "
           "free -m && df -h /")
ARGV = ("/usr/bin/ssh", "-F", "/dev/null", "-T", "-oBatchMode=yes",
        "-oStrictHostKeyChecking=yes", "-oUpdateHostKeys=no",
        "-oUserKnownHostsFile=/etc/pi3-status/known_hosts",
        "-oGlobalKnownHostsFile=/dev/null", "-oHostKeyAlias=pi3-status",
        "-oIdentityAgent=none", "-oIdentitiesOnly=yes", "-oForwardAgent=no",
        "-oClearAllForwardings=yes", "-oConnectTimeout=6",
        "-i", "/etc/pi3-status/key", "-p", "24025",
        "pi3-status@127.0.0.1", COMMAND)


def probe(request):
    if request != b"STATUS\n":
        return "DENIED"
    try:
        result = subprocess.run(ARGV, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, timeout=12, check=True,
                                env={"PATH": "/usr/bin:/bin"}, shell=False)
    except (OSError, subprocess.SubprocessError):
        return "UNAVAILABLE"
    rows = result.stdout.splitlines()
    if (len(rows) < 8 or not rows[0].startswith(b"Raspberry Pi 3 Model B Plus Rev ")
            or not rows[1].startswith(b"Linux ") or rows[2:5] != [b"active"] * 3
            or not any(r.startswith(b"Mem:") for r in rows[5:])
            or not rows[-1].endswith(b" /")):
        return "INVALID"
    return "HEALTHY"


if __name__ == "__main__":
    status = probe(sys.stdin.buffer.read(8)) if len(sys.argv) == 1 else "DENIED"
    print(status)
    sys.exit(0 if status == "HEALTHY" else 1)
