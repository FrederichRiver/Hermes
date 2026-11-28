#!/bin/sh
set -eu

supervisord -c /etc/supervisor/supervisord.conf

shutdown_supervisor() {
    supervisorctl -c /etc/supervisor/supervisord.conf shutdown
}

trap shutdown_supervisor TERM INT
tail -f /dev/null &
tail_pid=$!
wait "$tail_pid"
