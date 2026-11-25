#!/bin/sh

# ==============================================================================
# NewsFlash Telegram Bot - POSIX Process Manager (Linux / FreeBSD)
# Usage: ./start.sh [start|stop|restart|status]   (default: start / watchdog)
# ==============================================================================

BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
PYTHON_BIN="$BASE_DIR/venv/bin/python"
SCRIPT_PATH="$BASE_DIR/rss_bot.py"
ACTION="${1:-start}"

if [ ! -f "$PYTHON_BIN" ]; then
    PYTHON_BIN="python3"
fi

get_pid() {
    pgrep -f "$SCRIPT_PATH"
}

stop_bot() {
    PID="$(get_pid)"
    if [ -z "$PID" ]; then
        echo "RSS Bot is not running."
        return 0
    fi
    kill $PID 2>/dev/null || true
    sleep 2
    STILL="$(get_pid)"
    if [ -n "$STILL" ]; then
        kill -9 $STILL 2>/dev/null || true
        sleep 1
    fi
    echo "RSS Bot stopped."
}

start_bot() {
    PID="$(get_pid)"
    if [ -n "$PID" ]; then
        echo "RSS Bot is already running with PID: $PID"
        return 0
    fi
    nohup "$PYTHON_BIN" "$SCRIPT_PATH" >> "$BASE_DIR/boot.log" 2>&1 &
    sleep 2
    NEW_PID="$(get_pid)"
    if [ -n "$NEW_PID" ]; then
        echo "$(date): RSS Bot started successfully (PID: $NEW_PID)" >> "$BASE_DIR/watchdog.log"
        echo "RSS Bot started successfully with PID: $NEW_PID"
    else
        echo "Failed to start RSS Bot. Check $BASE_DIR/boot.log and $BASE_DIR/run.log:"
        tail -n 30 "$BASE_DIR/boot.log" 2>/dev/null || true
        tail -n 30 "$BASE_DIR/run.log" 2>/dev/null || true
        exit 1
    fi
}

case "$ACTION" in
    start)
        start_bot
        ;;
    stop)
        stop_bot
        ;;
    restart)
        stop_bot
        start_bot
        ;;
    status)
        PID="$(get_pid)"
        if [ -n "$PID" ]; then
            echo "RSS Bot is running (PID: $PID)"
        else
            echo "RSS Bot is stopped"
            exit 1
        fi
        ;;
    *)
        echo "Usage: $0 [start|stop|restart|status]"
        exit 1
        ;;
esac
