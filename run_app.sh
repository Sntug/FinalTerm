#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
link=/tmp/finalterm-neo4j-pilot
[ -e "$link" ] || ln -s "$PWD/.neo4j-pilot" "$link"
up() { nc -z 127.0.0.1 17687 2>/dev/null; }
if ! up; then
  (cd "$link" && ./bin/neo4j start)
  for _ in $(seq 90); do up && break; sleep 1; done
fi
up || { echo "Neo4j không lên ở 127.0.0.1:17687, xem $link/logs/neo4j.log" >&2; exit 1; }
py=.venv-a4/bin/python
[ -x "$py" ] || py=python3
exec "$py" -m streamlit run app/Home.py "$@"
