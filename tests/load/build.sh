#!/bin/bash
set -eu
here=$(pwd)
target=$here/.next/load-web
mkdir -p "$target"
cp -r web/{app,public,package.json,tsconfig.json,next.config.mjs,package-lock.json} "$target/"
ln -sfn "$here/web/node_modules" "$target/node_modules"
cd "$target"
API_ORIGIN=http://127.0.0.1:8115 npm run build
