# ---- Internship Agent — Oracle Cloud Always Free VM setup -------------------
# Tested target: Ubuntu 24.04 LTS (Python 3.12). Ubuntu 22.04 ships Python 3.10,
# which is too old (the agent needs 3.11+ for tomllib).
#
# Usage (on the VM, as a user with sudo):
#   REPO_URL="https://github.com/<you>/<repo>.git" bash deploy/oracle-cloud-setup.sh
# or, if you copied this folder to the VM already:
#   bash deploy/oracle-cloud-setup.sh
#
# The script is idempotent: safe to re-run after a `git pull`.
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/internship-agent}"
APP_USER="${APP_USER:-internship}"
REPO_URL="${REPO_URL:-}"
BRANCH="${BRANCH:-main}"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Checking Python version (need >= 3.11)"
if ! command -v python3 >/dev/null 2>&1; then
  sudo apt-get update -y && sudo apt-get install -y python3
fi
PY_VER="$(python3 -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
if python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "    python3 $PY_VER OK"
else
  echo "ERROR: python3 $PY_VER is too old. Use Ubuntu 24.04 (or install Python 3.11+)." >&2
  exit 1
fi

echo "==> Installing git (if needed)"
command -v git >/dev/null 2>&1 || { sudo apt-get update -y && sudo apt-get install -y git; }

echo "==> Creating service user '$APP_USER' and app dir '$APP_DIR'"
id -u "$APP_USER" >/dev/null 2>&1 || sudo useradd --system --create-home --shell /usr/sbin/nologin "$APP_USER"
sudo mkdir -p "$APP_DIR"
sudo chown "$APP_USER:$APP_USER" "$APP_DIR"

if [ -n "$REPO_URL" ]; then
  if [ -d "$APP_DIR/.git" ]; then
    echo "==> Updating existing checkout in $APP_DIR"
    sudo -u "$APP_USER" git -C "$APP_DIR" fetch --depth 1 origin "$BRANCH"
    sudo -u "$APP_USER" git -C "$APP_DIR" checkout -B "$BRANCH" "origin/$BRANCH"
  else
    echo "==> Cloning $REPO_URL ($BRANCH) into $APP_DIR"
    sudo -u "$APP_USER" git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$APP_DIR"
  fi
else
  echo "==> No REPO_URL given; syncing current folder into $APP_DIR"
  sudo cp -a "$SRC_DIR/." "$APP_DIR/"
  sudo chown -R "$APP_USER:$APP_USER" "$APP_DIR"
fi

echo "==> Preparing data directories and .env"
sudo -u "$APP_USER" mkdir -p "$APP_DIR/data/inbox" "$APP_DIR/data/outbox" "$APP_DIR/data/raw" "$APP_DIR/logs"
if [ ! -f "$APP_DIR/.env" ]; then
  sudo -u "$APP_USER" cp "$APP_DIR/.env.example" "$APP_DIR/.env"
  sudo chmod 600 "$APP_DIR/.env"
  echo "    Created $APP_DIR/.env — edit it and paste SMTP_PASS or RESEND_API_KEY."
else
  echo "    Keeping existing $APP_DIR/.env"
fi

echo "==> Installing systemd service + timer"
sudo cp "$APP_DIR/deploy/systemd/internship-agent.service" /etc/systemd/system/internship-agent.service
sudo cp "$APP_DIR/deploy/systemd/internship-agent.timer" /etc/systemd/system/internship-agent.timer
sudo systemctl daemon-reload
sudo systemctl enable --now internship-agent.timer

echo
echo "Done. Next steps:"
echo "  1. sudo -u $APP_USER nano $APP_DIR/.env      # add SMTP_PASS (Gmail App Password) or RESEND_API_KEY"
echo "  2. sudo -u $APP_USER bash -c 'cd $APP_DIR && python3 -m internship_agent test-email'"
echo "  3. sudo -u $APP_USER bash -c 'cd $APP_DIR && python3 -m internship_agent run --dry-run'"
echo "  4. systemctl list-timers internship-agent.timer   # verify 02:00/14:00 UTC schedule"
echo "  5. Put your LinkedIn export in $APP_DIR/data/inbox/ (see data/inbox/README.md)"
echo
echo "To run the dashboard:  sudo -u $APP_USER bash -c 'cd $APP_DIR && python3 -m internship_agent web --port 8765'"
echo "(keep host 127.0.0.1 and reach it via an SSH tunnel: ssh -L 8765:127.0.0.1:8765 ubuntu@<vm-ip>)"
