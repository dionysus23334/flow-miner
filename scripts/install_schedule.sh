#!/bin/zsh
# 安装每日 08:00 自动生成 AI 日报的 launchd 任务。
#   ./scripts/install_schedule.sh            仅安装每日抓取
#   ./scripts/install_schedule.sh --server   另装一个开机常驻的网站服务（http://127.0.0.1:8765）
set -e
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${PYTHON:-$(command -v python3)}"
LOGS="$HOME/Library/Logs/AIDaily"
AGENTS="$HOME/Library/LaunchAgents"
mkdir -p "$LOGS" "$AGENTS"

write_plist() { # label args... (最后一个参数是额外 XML)
  local label=$1 extra=$2; shift 2
  local args=""
  for a in "$@"; do args+="<string>$a</string>"; done
  cat > "$AGENTS/$label.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$label</string>
  <key>ProgramArguments</key><array>$args</array>
  <key>WorkingDirectory</key><string>$ROOT</string>
  <key>StandardOutPath</key><string>$LOGS/${label##*.}.log</string>
  <key>StandardErrorPath</key><string>$LOGS/${label##*.}.log</string>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
  $extra
</dict></plist>
PLIST
  launchctl bootout "gui/$(id -u)/$label" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$AGENTS/$label.plist"
  echo "已安装 $label"
}

write_plist com.aidaily.fetch \
  "<key>StartCalendarInterval</key><dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>" \
  "$PY" "$ROOT/run.py" fetch --export

if [[ "$1" == "--server" ]]; then
  write_plist com.aidaily.server "<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>" "$PY" "$ROOT/run.py" serve
fi
echo "Python: $PY"
echo "日志：$LOGS"
echo "立即试跑：launchctl kickstart gui/$(id -u)/com.aidaily.fetch"
