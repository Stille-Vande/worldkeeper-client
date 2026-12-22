#!/bin/bash
set -euo pipefail
# Only the game remains in this container. Host-side services handle logs/backups.
for folder in database hak modules nwsync override portraits saves servervault tlk development music sounds movies; do
  mkdir -p "/nwn/home/$folder"
done
if [ "${NWNX_SQL_TYPE:-}" = MYSQL ] && [ "${NWNX_SQL_HOST:-}" = localhost ]; then
  ready=false
  for attempt in {1..120}; do
    if MYSQL_PWD="${NWNX_SQL_PASSWORD:?Missing database credential}" mariadb \
      --protocol=socket --socket=/run/mysqld/mysqld.sock --skip-ssl \
      --connect-timeout=2 --user="${NWNX_SQL_USERNAME:?Missing database account}" \
      --database="${NWNX_SQL_DATABASE:?Missing database assignment}" \
      --batch --skip-column-names --execute='SELECT 1' >/dev/null 2>&1; then
      ready=true; break
    fi
    sleep 1
  done
  if [ "$ready" != true ]; then
    echo 'The private database connection is unavailable; the game will retry on container restart.' >&2
    exit 75
  fi
fi
case "${NWNX_ENABLED:-true}" in
  true)
    export LD_PRELOAD=/nwn/nwnx/NWNX_Core.so
    export NWNX_CORE_LOAD_PATH=/nwn/nwnx
    export NWNX_CORE_NWNX_RESOURCE_DIRECTORY_PATH=/opt/nwn-hosting/nwscript
    export NWNX_CORE_SKIP_ALL=y
    export NWNX_SERVERLOGREDIRECTOR_SKIP="${NWNX_SERVERLOGREDIRECTOR_SKIP:-n}"
    export NWNX_CORE_LOG_LEVEL=4
    export NWNX_SERVERLOGREDIRECTOR_LOG_LEVEL=6
    ;;
  false) unset LD_PRELOAD NWN_LD_PRELOAD ;;
  *) echo 'NWNX_ENABLED must be true or false' >&2; exit 64 ;;
esac
args=(-userdirectory /nwn/home -port "${NWN_PORT:-5221}" -interactive
  -servername "${NWN_SERVERNAME:-NWN Hosting}" -module "${NWN_MODULE:?Select a module first}"
  -publicserver "${NWN_PUBLICSERVER:-0}" -maxclients "${NWN_MAXCLIENTS:-32}"
  -servervault "${NWN_SERVERVAULT:-1}" -oneparty "${NWN_ONEPARTY:-0}" -pauseandplay "${NWN_PAUSEANDPLAY:-0}" -pvp "${NWN_PVP:-1}"
  -elc "${NWN_ELC:-1}" -ilr "${NWN_ILR:-1}" -difficulty "${NWN_DIFFICULTY:-3}"
  -minlevel "${NWN_MINLEVEL:-1}" -maxlevel "${NWN_MAXLEVEL:-40}"
  -autosaveinterval "${NWN_AUTOSAVEINTERVAL:-0}"
  -reloadwhenempty "${NWN_RELOADWHENEMPTY:-0}"
  -playerpassword "${NWN_PLAYERPASSWORD:-}" -dmpassword "${NWN_DMPASSWORD:?Missing DM credential}"
  -adminpassword "${NWN_ADMINPASSWORD:?Missing engine administration credential}")
if [ -n "${NWN_NWSYNCURL:-}" ]; then args+=(-nwsyncurl "$NWN_NWSYNCURL"); fi
if [ -n "${NWN_NWSYNCHASH:-}" ]; then args+=(-nwsynchash "$NWN_NWSYNCHASH"); fi
exec /nwn/data/bin/linux-amd64/nwserver "${args[@]}"
