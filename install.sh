#!/usr/bin/env bash
set -e

# ===============================
# devopsfetch installer (clean)
# ===============================

PYTHON_BIN=$(which python3 || true)
if [ -z "$PYTHON_BIN" ]; then
  echo "python3 is required. Please install it first." >&2
  exit 1
fi

INSTALL_PATH="/usr/local/bin/devopsfetch.py"
SERVICE_PATH="/etc/systemd/system/devopsfetch.service"
LOGROTATE_PATH="/etc/logrotate.d/devopsfetch"
LOG_DIR="/var/log/devopsfetch"

echo "[+] Installing devopsfetch..."

# ------------------------------
# Copy main script
# ------------------------------
cp devopsfetch.py "$INSTALL_PATH"
chmod +x "$INSTALL_PATH"

# ------------------------------
# Create systemd service
# ------------------------------
cat > "$SERVICE_PATH" <<'EOF'
[Unit]
Description=devopsfetch monitor
After=network.target docker.service

[Service]
Type=simple
User=root
ExecStart=/usr/bin/python3 /usr/local/bin/devopsfetch.py --monitor --interval 300
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

# ------------------------------
# Create logrotate configuration
# ------------------------------
cat > "$LOGROTATE_PATH" <<'EOF'
/var/log/devopsfetch/devopsfetch.log {
    rotate 7
    daily
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
EOF

# ------------------------------
# Prepare log directory
# ------------------------------
mkdir -p "$LOG_DIR"
chown root:root "$LOG_DIR"
chmod 750 "$LOG_DIR"

# ------------------------------
# Check Python dependencies
# ------------------------------
echo "[+] Checking Python dependencies..."
python3 - <<'EOF'
import importlib
missing = []
for pkg in ["tabulate", "docker", "psutil"]:
    try:
        importlib.import_module(pkg)
    except ImportError:
        missing.append(pkg)
if missing:
    print(f"[!] Missing: {', '.join(missing)}")
    print("    Please install them manually with one of these commands:")
    print("    sudo apt install python3-tabulate python3-docker python3-psutil -y")
    print("    or: sudo pip install tabulate docker psutil --break-system-packages")
else:
    print("[+] All required Python modules are installed.")
EOF

# ------------------------------
# Enable and start the service
# ------------------------------
systemctl daemon-reload
systemctl enable --now devopsfetch.service || true

echo "[+] Installation complete!"
echo "✅ Check service: systemctl status devopsfetch.service"
echo "📄 Logs: /var/log/devopsfetch/devopsfetch.log"

