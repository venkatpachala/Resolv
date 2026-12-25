#!/usr/bin/env bash
# Ubuntu 24.04, on an ALREADY provisioned Always Free-eligible VM only.
set -Eeuo pipefail
umask 077
[[ $EUID == 0 ]] || { echo 'Run bootstrap with sudo.' >&2; exit 1; }
hostname=${1:?Usage: bootstrap.sh public-hostname certificate-email deployment-user}
email=${2:?Certificate contact email required}
deploy_user=${3:?Existing SSH deployment user required}
id "$deploy_user" >/dev/null
source /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 24.04 ]] || { echo 'This bootstrap targets Ubuntu 24.04 only.' >&2; exit 1; }
apt-get update
apt-get install -y docker.io docker-compose-v2 age curl python3
systemctl enable --now docker
install -d -m 755 /opt/d2c /opt/d2c/releases
chown "$deploy_user" /opt/d2c/releases
install -d -m 700 /opt/d2c/shared /opt/d2c/recovery /opt/d2c/backups
if [[ ! -f /opt/d2c/recovery/age.key ]]; then
    age-keygen -o /opt/d2c/recovery/age.key 2>/dev/null
fi
recipient=$(age-keygen -y /opt/d2c/recovery/age.key)
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
python3 "$script_dir/init_config.py" --directory /opt/d2c/shared \
    --hostname "$hostname" --email "$email" --backup-recipient "$recipient"
for kind in backup watchdog; do
    install -m 644 "$script_dir/d2c-$kind.service" "/etc/systemd/system/d2c-$kind.service"
    install -m 644 "$script_dir/d2c-$kind.timer" "/etc/systemd/system/d2c-$kind.timer"
done
systemctl daemon-reload
systemctl enable --now d2c-backup.timer d2c-watchdog.timer
echo 'Host prepared. No cloud resources or paid model endpoints were created.'
echo 'Store /opt/d2c/recovery/age.key and /opt/d2c/shared securely OFF-HOST.'
echo 'Configure ingress for SSH, HTTP and HTTPS. Database and model ports stay private.'
