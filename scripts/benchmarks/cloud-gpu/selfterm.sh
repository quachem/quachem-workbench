#!/bin/bash
# Terminates this Lambda instance through the API. The key is read from a root-only file.
id="$(cat /root/.qcw-instance-id)"
for i in 1 2 3 4 5 6; do
  code=$(curl -s -o /root/selfterm-response.json -w '%{http_code}' -X POST \
    -H @/root/.lambda-auth-header -H 'Content-Type: application/json' \
    -d "{\"instance_ids\":[\"$id\"]}" https://cloud.lambda.ai/api/v1/instance-operations/terminate)
  echo "$(date -u +%FT%TZ) attempt $i http $code" >> /root/selfterm.log
  [ "$code" = 200 ] && exit 0
  sleep 30
done
