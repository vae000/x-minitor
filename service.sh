#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="${ROOT}/run/x-tweet-monitor.pid"
LOG_DIR="${ROOT}/logs"
APP_NAME="x-tweet-monitor"

cd "${ROOT}"

usage() {
    echo "用法: $0 {start|stop|restart|status}"
    exit 1
}

ensure_uv() {
    if ! command -v uv >/dev/null 2>&1; then
        echo "错误: 未找到 uv，请先安装 uv" >&2
        exit 1
    fi
}

is_running() {
    [[ -f "${PID_FILE}" ]] || return 1
    local pid
    pid="$(cat "${PID_FILE}")"
    kill -0 "${pid}" 2>/dev/null
}

get_pid() {
    if [[ -f "${PID_FILE}" ]]; then
        cat "${PID_FILE}"
    fi
}

cmd_start() {
    ensure_uv
    mkdir -p "${ROOT}/run" "${LOG_DIR}"

    if is_running; then
        echo "${APP_NAME} 已在运行 (PID: $(get_pid))"
        return 0
    fi

    echo "启动 ${APP_NAME}..."
    nohup uv run x-tweet-monitor >> "${LOG_DIR}/nohup.out" 2>&1 &
    echo $! > "${PID_FILE}"

    sleep 1
    if is_running; then
        echo "${APP_NAME} 已启动 (PID: $(get_pid))"
        echo "日志文件: ${LOG_DIR}/app.log"
    else
        echo "启动失败，请查看 ${LOG_DIR}/nohup.out" >&2
        rm -f "${PID_FILE}"
        exit 1
    fi
}

cmd_stop() {
    if ! is_running; then
        echo "${APP_NAME} 未运行"
        rm -f "${PID_FILE}"
        return 0
    fi

    local pid
    pid="$(get_pid)"
    echo "停止 ${APP_NAME} (PID: ${pid})..."
    kill -TERM "${pid}"

    for _ in $(seq 1 15); do
        if ! kill -0 "${pid}" 2>/dev/null; then
            rm -f "${PID_FILE}"
            echo "${APP_NAME} 已停止"
            return 0
        fi
        sleep 1
    done

    echo "进程未响应，强制终止..."
    kill -KILL "${pid}" 2>/dev/null || true
    rm -f "${PID_FILE}"
    echo "${APP_NAME} 已强制停止"
}

cmd_restart() {
    if is_running; then
        echo "重启 ${APP_NAME}..."
        cmd_stop
        sleep 1
    else
        echo "${APP_NAME} 未运行，直接启动..."
    fi
    cmd_start
}

cmd_status() {
    if is_running; then
        local pid
        pid="$(get_pid)"
        echo "状态: 运行中"
        echo "PID:  ${pid}"
        echo "日志: ${LOG_DIR}/app.log"
        if [[ -f "${LOG_DIR}/app.log" ]]; then
            echo "日志大小: $(du -h "${LOG_DIR}/app.log" | cut -f1)"
            echo "--- 最近 5 行 ---"
            tail -n 5 "${LOG_DIR}/app.log"
        fi
    else
        echo "状态: 已停止"
        rm -f "${PID_FILE}"
        exit 1
    fi
}

[[ $# -eq 1 ]] || usage

case "$1" in
    start)   cmd_start ;;
    stop)    cmd_stop ;;
    restart) cmd_restart ;;
    status)  cmd_status ;;
    *)       usage ;;
esac
