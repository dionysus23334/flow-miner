#!/bin/zsh
for l in com.aidaily.fetch com.aidaily.server; do
  launchctl bootout "gui/$(id -u)/$l" 2>/dev/null && echo "已卸载 $l"
  rm -f "$HOME/Library/LaunchAgents/$l.plist"
done
