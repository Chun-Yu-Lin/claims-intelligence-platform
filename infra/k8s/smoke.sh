#!/usr/bin/env bash
# Waits until the 20 seeded claims have all left the automated states, then prints the counts.
set -euo pipefail
psql() { kubectl exec statefulset/postgres -- psql -U claims -d claims -tAc "$1"; }
deadline=$((SECONDS + 900))
while (( SECONDS < deadline )); do
  total=$(psql "select count(*) from claims" 2>/dev/null || echo 0)
  busy=$(psql "select count(*) from claims where status in \
('RECEIVED','EXTRACTED','CHECKED','AGENT_REVIEWED')" 2>/dev/null || echo -1)
  echo "claims: ${total} total, ${busy} still in progress"
  if [[ "$total" == "20" && "$busy" == "0" ]]; then
    kubectl exec statefulset/postgres -- psql -U claims -d claims \
      -c "select status, count(*) from claims group by 1 order by 1"
    exit 0
  fi
  sleep 10
done
echo "timed out waiting for claims to settle" >&2
exit 1
