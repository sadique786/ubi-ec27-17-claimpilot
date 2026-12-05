#!/usr/bin/env bash
# Linux system memory sampler for the 8 GB runner (AC-07 measurement method).
#
#   ./infra/bench/system-monitor.sh start DIR   # samples /proc every second in the background
#   ./infra/bench/system-monitor.sh stop DIR    # stops it and writes DIR/summary.md
#
# Records MemAvailable and swap traffic every second, then reports the lowest
# MemAvailable, whether any page was swapped out, each container's peak memory from its
# cgroup (memory.peak), and the disk left. The runner's capacity is reported apart from
# what ClaimPilot itself used.
set -euo pipefail

cmd="${1:?start or stop}"
dir="${2:?output directory}"
mkdir -p "$dir"

meminfo() { awk -v k="$1" '$1 == k":" {print $2}' /proc/meminfo; }
vmstat_value() { awk -v k="$1" '$1 == k {print $2}' /proc/vmstat; }

case "$cmd" in
start)
    {
        nproc | sed 's/^/cpus=/'
        echo "mem_total_mb=$(($(meminfo MemTotal) / 1024))"
        echo "swap_total_mb=$(($(meminfo SwapTotal) / 1024))"
        echo "pswpout_start=$(vmstat_value pswpout)"
        df -BM --output=avail / | tail -n 1 | tr -d ' M' | sed 's/^/disk_free_start_mb=/'
    } >"$dir/capacity.env"
    (
        echo "epoch,mem_available_mb,swap_free_mb,pswpout"
        while true; do
            echo "$(date +%s),$(($(meminfo MemAvailable) / 1024)),$(($(meminfo SwapFree) / 1024)),$(vmstat_value pswpout)"
            sleep 1
        done
    ) >"$dir/system.csv" &
    echo $! >"$dir/monitor.pid"
    ;;
stop)
    kill "$(cat "$dir/monitor.pid")" 2>/dev/null || true
    # shellcheck disable=SC1091
    source "$dir/capacity.env"
    min_available="$(tail -n +2 "$dir/system.csv" | cut -d, -f2 | sort -n | head -n 1)"
    pswpout_end="$(vmstat_value pswpout)"
    disk_free_end="$(df -BM --output=avail / | tail -n 1 | tr -d ' M')"
    {
        echo "## Runner capacity (the machine, not ClaimPilot)"
        echo ""
        echo "| CPUs | RAM | Swap | Free disk at start | Free disk at end |"
        echo "|---|---|---|---|---|"
        echo "| $cpus | ${mem_total_mb} MB | ${swap_total_mb} MB | ${disk_free_start_mb} MB | ${disk_free_end} MB |"
        echo ""
        echo "## ClaimPilot measured"
        echo ""
        echo "- Lowest MemAvailable during the run: **${min_available} MB**"
        echo "- Pages swapped out during the run: **$((pswpout_end - pswpout_start))** (pass rule: 0)"
        echo ""
        echo "| Container | Peak memory (cgroup memory.peak) |"
        echo "|---|---|"
        for id in $(docker ps -q); do
            name="$(docker inspect --format '{{.Name}}' "$id" | tr -d /)"
            full="$(docker inspect --format '{{.Id}}' "$id")"
            peak_file="/sys/fs/cgroup/system.slice/docker-${full}.scope/memory.peak"
            if [[ -r "$peak_file" ]]; then
                echo "| $name | $(($(cat "$peak_file") / 1048576)) MB |"
            else
                echo "| $name | not available ($peak_file) |"
            fi
        done
    } >"$dir/summary.md"
    cat "$dir/summary.md"
    ;;
*)
    echo "usage: $0 start|stop DIR" >&2
    exit 2
    ;;
esac
