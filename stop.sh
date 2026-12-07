#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
repo_dir="$PWD"
neo4j_dir="$repo_dir/.neo4j-pilot"
pid_file="$repo_dir/.streamlit_app.pid"
link="${NEO4J_LINK:-/tmp/finalterm-neo4j-pilot}"

if [ -f "$pid_file" ]; then
  pid="$(tr -d '[:space:]' < "$pid_file")"
  if [[ ! "$pid" =~ ^[0-9]+$ ]]; then
    rm -f "$pid_file"
    echo "File PID không hợp lệ; đã xóa $pid_file"
  elif kill -0 "$pid" 2>/dev/null; then
    cmd="$(ps -p "$pid" -o command= 2>/dev/null || true)"
    if [[ "$cmd" == *streamlit* && "$cmd" == *"$repo_dir/app/Home.py"* ]]; then
      kill "$pid"
      for _ in $(seq 50); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 0.1
      done
      rm -f "$pid_file"
      echo "Đã tắt app (PID $pid)"
    else
      echo "Cảnh báo: PID $pid không phải app của checkout này; giữ nguyên"
    fi
  else
    rm -f "$pid_file"
    echo "App không chạy (đã xóa PID cũ)"
  fi
else
  echo "App không chạy (không có file PID)"
fi

if [ ! -d "$neo4j_dir" ]; then
  echo "Không thấy $neo4j_dir; bỏ qua bước tắt Neo4j"
elif [ -L "$link" ] && [ "$(readlink "$link")" = "$neo4j_dir" ]; then
  (cd "$link" && ./bin/neo4j stop)
elif [ -e "$link" ] || [ -L "$link" ]; then
  echo "Cảnh báo: $link không trỏ tới $neo4j_dir; bỏ qua bước tắt Neo4j"
else
  echo "Neo4j link $link chưa tồn tại; bỏ qua bước tắt Neo4j"
fi
