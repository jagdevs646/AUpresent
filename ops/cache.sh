#!/bin/bash
set -eu
docker start rollcall-cache >/dev/null 2>&1 || docker run -d --name rollcall-cache \
  -p 127.0.0.1:56379:6379 redis:7-alpine redis-server --save '' --appendonly no \
  --maxmemory 96mb --maxmemory-policy volatile-ttl
