#!/bin/bash
# Launch Chrome with remote debugging for AP browser control.
# Chrome 146+ requires a non-default --user-data-dir for CDP.
#
# Sign into your accounts in this Chrome window once — sessions persist.

pkill -f "/opt/google/chrome/chrome" 2>/dev/null
sleep 1
rm -f ~/.config/chrome-debug/SingletonLock 2>/dev/null

google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.config/chrome-debug" \
  --no-first-run \
  "$@" &

disown
echo "Chrome launched with CDP on port 9222"
echo "Sign into your accounts if this is the first time."
