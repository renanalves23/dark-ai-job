#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -eq 0 ]; then
    PORTS=(3000 8000)
else
    PORTS=("$@")
fi

for port in "${PORTS[@]}"; do
    if ! [[ "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
        echo "❌ Porta inválida: $port"
        exit 1
    fi
done

PIDS=()
for port in "${PORTS[@]}"; do
    while IFS= read -r pid; do
        if [ -n "$pid" ]; then
            PIDS+=("$pid")
        fi
    done < <(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)
done

if [ "${#PIDS[@]}" -eq 0 ]; then
    echo "✅ Nenhum processo escutando nas portas: ${PORTS[*]}"
    exit 0
fi

mapfile -t UNIQUE_PIDS < <(printf '%s\n' "${PIDS[@]}" | sort -u)

echo "🔎 Encerrando processos nas portas ${PORTS[*]}: ${UNIQUE_PIDS[*]}"
kill "${UNIQUE_PIDS[@]}"

sleep 1

FORCE_KILL_PIDS=()
for pid in "${UNIQUE_PIDS[@]}"; do
    if kill -0 "$pid" 2>/dev/null; then
        FORCE_KILL_PIDS+=("$pid")
    fi
done

if [ "${#FORCE_KILL_PIDS[@]}" -gt 0 ]; then
    echo "⚠️  Forçando encerramento: ${FORCE_KILL_PIDS[*]}"
    kill -9 "${FORCE_KILL_PIDS[@]}"
fi

echo "✅ Portas liberadas: ${PORTS[*]}"
