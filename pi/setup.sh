#!/usr/bin/env bash
# Leuchtfeuer network box. Raspberry Pi OS Bookworm with NetworkManager.
# Idempotent: safe to run again after a reboot or a failed attempt.
#
#   sudo pi/setup.sh [wlan1]
#
# Fallback ladder (stop at the first that works):
#   L2  captive portal opens by itself
#   L1  no popup, but any http:// address opens Leuchtfeuer (DNS catch-all)
#   L0  phone hotspot with mobile data off + QR code to the laptop
set -euo pipefail

AP_IF="${1:-wlan1}"
SSID="LEUCHTFEUER-HILFE"
AP_IP="10.42.0.1/24"
BRAIN_IF="eth0"
BRAIN_IP="10.43.0.1/24"
CHANNEL="${CHANNEL:-6}"
WEB_ROOT="/var/www/leuchtfeuer"
HERE="$(cd "$(dirname "$0")" && pwd)"

if [ "$(id -u)" -ne 0 ]; then
  echo "Run with sudo." >&2
  exit 1
fi

echo "== 1/6  AP capability of $AP_IF"
if ! iw list 2>/dev/null | grep -A 10 "Supported interface modes" | grep -q "\* AP"; then
  echo "WARNING: no adapter reports AP mode. Falling back to the built-in wlan0." >&2
  AP_IF="wlan0"
fi
ip link show "$AP_IF" >/dev/null || { echo "Interface $AP_IF not found."; exit 1; }

echo "== 2/6  open access point $SSID on $AP_IF (channel $CHANNEL)"
nmcli con delete lf-ap >/dev/null 2>&1 || true
nmcli con add type wifi ifname "$AP_IF" con-name lf-ap autoconnect yes ssid "$SSID"
nmcli con modify lf-ap \
  802-11-wireless.mode ap \
  802-11-wireless.band bg \
  802-11-wireless.channel "$CHANNEL" \
  ipv4.method shared ipv4.addresses "$AP_IP" \
  ipv6.method disabled

echo "== 3/6  DNS catch-all"
install -d /etc/NetworkManager/dnsmasq-shared.d
install -m 644 "$HERE/nm/leuchtfeuer-dnsmasq.conf" /etc/NetworkManager/dnsmasq-shared.d/leuchtfeuer.conf

echo "== 4/6  wired link to the laptop Brain ($BRAIN_IP)"
if ip link show "$BRAIN_IF" >/dev/null 2>&1; then
  nmcli con delete lf-brain >/dev/null 2>&1 || true
  nmcli con add type ethernet ifname "$BRAIN_IF" con-name lf-brain \
    ipv4.method manual ipv4.addresses "$BRAIN_IP" ipv6.method disabled
  nmcli con up lf-brain || echo "  (cable not plugged in yet - fine)"
else
  echo "  no $BRAIN_IF, skipping. The laptop can join the Wi-Fi instead (see dnsmasq conf)."
fi

echo "== 5/6  nginx"
apt-get install -y nginx >/dev/null
install -d "$WEB_ROOT/cache"
if [ ! -f "$WEB_ROOT/index.html" ]; then
  cat > "$WEB_ROOT/index.html" <<'HTML'
<!doctype html><meta charset="utf-8"><title>Leuchtfeuer</title>
<body style="font-family:system-ui;background:#000;color:#FFB000;padding:2rem">
<h1>Leuchtfeuer</h1><p>Netz steht. Web-App noch nicht deployt (pi/deploy_web.sh).</p>
HTML
fi
echo '{"notices":[]}' > "$WEB_ROOT/cache/notices.json"
install -m 644 "$HERE/nginx/leuchtfeuer.conf" /etc/nginx/sites-available/leuchtfeuer
ln -sf /etc/nginx/sites-available/leuchtfeuer /etc/nginx/sites-enabled/leuchtfeuer
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx || systemctl restart nginx

echo "== 6/6  notices cache timer (degraded mode)"
cat > /etc/systemd/system/lf-notices-cache.service <<'UNIT'
[Unit]
Description=Cache the latest Leuchtfeuer notices for degraded mode
[Service]
Type=oneshot
ExecStart=/bin/sh -c 'curl -sf --max-time 5 http://10.43.0.2:8080/api/notices?lang=de -o /var/www/leuchtfeuer/cache/notices.json.tmp && mv /var/www/leuchtfeuer/cache/notices.json.tmp /var/www/leuchtfeuer/cache/notices.json'
UNIT
cat > /etc/systemd/system/lf-notices-cache.timer <<'UNIT'
[Unit]
Description=Refresh the Leuchtfeuer notices cache every minute
[Timer]
OnBootSec=30s
OnUnitActiveSec=60s
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now lf-notices-cache.timer

nmcli con down lf-ap >/dev/null 2>&1 || true
nmcli con up lf-ap

cat <<DONE

Leuchtfeuer network box is up.
  SSID        $SSID (open)
  Pi          ${AP_IP%/*}
  Brain       10.43.0.2:8080 over $BRAIN_IF
  Web root    $WEB_ROOT

Check:   nmcli dev wifi list | head   /   systemctl status nginx
Deploy:  pi/deploy_web.sh   (run on the laptop)
Fallback: L2 portal -> L1 DNS catch-all + QR -> L0 phone hotspot
DONE
