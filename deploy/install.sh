#!/bin/sh
# Installiert/aktualisiert das Kobo-Dashboard als Systemdienst.
# Aufruf aus dem Repo-Ordner:  sudo ./deploy/install.sh
set -eu

APP_DIR=/opt/kobodash
CONF_DIR=/etc/kobodash
DATA_DIR=/var/lib/kobodash
SRC_DIR=$(cd "$(dirname "$0")/.." && pwd)

if [ "$(id -u)" -ne 0 ]; then
    echo "Bitte mit sudo ausführen: sudo ./deploy/install.sh" >&2
    exit 1
fi

echo "==> Pakete installieren"
apt-get update -qq
apt-get install -y -qq python3 python3-venv python3-pip fonts-dejavu-core git >/dev/null

echo "==> Benutzer 'kobodash' anlegen"
id kobodash >/dev/null 2>&1 || useradd --system --home "$DATA_DIR" --shell /usr/sbin/nologin kobodash

if [ "$SRC_DIR" != "$APP_DIR" ]; then
    echo "==> Programm nach $APP_DIR kopieren"
    mkdir -p "$APP_DIR"
    cp -r "$SRC_DIR/kobodash" "$SRC_DIR/requirements.txt" "$SRC_DIR/config.example.yaml" "$APP_DIR/"
fi

echo "==> Python-Umgebung einrichten (dauert auf dem Pi ein paar Minuten)"
[ -d "$APP_DIR/.venv" ] || python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

echo "==> Konfiguration"
mkdir -p "$CONF_DIR" "$DATA_DIR"
chown kobodash:kobodash "$DATA_DIR"
if [ ! -f "$CONF_DIR/config.yaml" ]; then
    cp "$SRC_DIR/config.example.yaml" "$CONF_DIR/config.yaml"
    echo "    $CONF_DIR/config.yaml angelegt"
fi
if [ ! -f "$CONF_DIR/kobodash.env" ]; then
    cp "$SRC_DIR/deploy/kobodash.env.example" "$CONF_DIR/kobodash.env"
    TOKEN=$(python3 -c "import secrets; print(secrets.token_hex(16))")
    sed -i "s/^KOBODASH_DEVICE_TOKEN=.*/KOBODASH_DEVICE_TOKEN=$TOKEN/" "$CONF_DIR/kobodash.env"
    echo "    $CONF_DIR/kobodash.env angelegt, Geräte-Token: $TOKEN"
fi
chown root:kobodash "$CONF_DIR/config.yaml" "$CONF_DIR/kobodash.env"
chmod 640 "$CONF_DIR/config.yaml" "$CONF_DIR/kobodash.env"

echo "==> Dienst einrichten"
cp "$SRC_DIR/deploy/kobodash.service" /etc/systemd/system/kobodash.service
systemctl daemon-reload
systemctl enable kobodash >/dev/null 2>&1
systemctl restart kobodash

IP=$(hostname -I | awk '{print $1}')
echo
echo "Fertig. Vorschau im Browser:  http://$IP:8080/"
echo "Zugangsdaten eintragen:       sudo nano $CONF_DIR/kobodash.env"
echo "Danach neu starten:           sudo systemctl restart kobodash"
