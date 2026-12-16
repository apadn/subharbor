#!/bin/sh
set -eu

PUID="${PUID:-10001}"
PGID="${PGID:-10001}"

if [ "$(id -u)" = "0" ]; then
  case "$PUID" in
    ''|*[!0-9]*) echo "PUID 必须是数字：$PUID" >&2; exit 1 ;;
  esac
  case "$PGID" in
    ''|*[!0-9]*) echo "PGID 必须是数字：$PGID" >&2; exit 1 ;;
  esac

  if [ "$PGID" != "$(id -g subharbor)" ]; then
    groupmod -o -g "$PGID" subharbor
  fi
  if [ "$PUID" != "$(id -u subharbor)" ]; then
    usermod -o -u "$PUID" subharbor
  fi

  chown -R "$PUID:$PGID" /data /home/subharbor 2>/dev/null || true
  exec gosu "$PUID:$PGID" "$@"
fi

exec "$@"
