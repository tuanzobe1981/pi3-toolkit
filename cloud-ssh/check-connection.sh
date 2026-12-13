#!/bin/sh
set -eu
fail() { echo "CLOUD_SSH=CHUA_XAC_MINH ($1)" >&2; exit 1; }
command -v nc >/dev/null || fail nc
for file in pi3_cloud_known_hosts pi3_cloud_gateway pi3_cloud_target; do
  test -s "$HOME/.ssh/$file" || fail "$file"
done
for host in pi3-cloud-gateway pi3-via-cloud; do
  cfg=$(ssh -G -o BatchMode=yes "$host") || fail ssh-config
  require() { printf '%s\n' "$cfg" | grep -Fxq "$1" || fail "$host $1"; }
  require "stricthostkeychecking true"
  require "forwardagent no"
  require "batchmode yes"
  if [ "$host" = pi3-cloud-gateway ]; then
    require "hostkeyalias pi3-cloud-gateway"
    require "user pi3-cloud-relay"
    name=$(printf '%s\n' "$cfg" | awk '$1=="hostname"{print $2}')
    case "$name" in ''|*.invalid|localhost|127.*|192.168.*|pi3-cloud-gateway) fail gateway;; esac
  else
    require "hostname 127.0.0.1"
    require "port 24025"
    require "hostkeyalias pi3-cloud-target"
    require "user pi3-status"
    require "proxyjump pi3-cloud-gateway"
  fi
done
ssh -o BatchMode=yes pi3-via-cloud 'hostname && date -Is && uptime' || fail login
ssh -o BatchMode=yes pi3-via-cloud 'cat /proc/device-tree/model && echo && uname -sr && systemctl is-active ssh pi3ui.service erp-ssh-linux-tunnel.service && free -m && df -h /' || fail status
echo 'STATUS_COMMANDS=OK'
