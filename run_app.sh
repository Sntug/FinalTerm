#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
repo_dir="$PWD"
neo4j_dir="$repo_dir/.neo4j-pilot"
pid_file="$repo_dir/.streamlit_app.pid"
link="${NEO4J_LINK:-/tmp/finalterm-neo4j-pilot}"

if [ -L "$link" ]; then
  target="$(readlink "$link")"
  if [ "$target" != "$neo4j_dir" ]; then
    echo "Lỗi: $link đang trỏ tới checkout khác ($target), không tự ghi đè để tránh đụng $neo4j_dir" >&2
    exit 1
  fi
elif [ -e "$link" ]; then
  echo "Lỗi: $link đã tồn tại và không phải symlink tới $neo4j_dir" >&2
  exit 1
else
  ln -s "$neo4j_dir" "$link"
fi

up() { nc -z 127.0.0.1 17687 2>/dev/null; }
if ! up; then
  (cd "$link" && ./bin/neo4j start)
  for _ in $(seq 90); do up && break; sleep 1; done
fi
up || { echo "Neo4j không lên ở 127.0.0.1:17687, xem $link/logs/neo4j.log" >&2; exit 1; }
py=.venv-a4/bin/python
[ -x "$py" ] || py=python3
printf '%s\n' "$$" > "$pid_file"
exec "$py" -m streamlit run "$repo_dir/app/Home.py" "$@"
