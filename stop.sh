#!/usr/bin/env bash
set -uo pipefail
cd "$(dirname "$0")"
pkill -f "streamlit run app/Home.py" && echo "Đã tắt app" || echo "App không chạy"
link=/tmp/finalterm-neo4j-pilot
[ -e "$link" ] || ln -s "$PWD/.neo4j-pilot" "$link"
(cd "$link" && ./bin/neo4j stop)
