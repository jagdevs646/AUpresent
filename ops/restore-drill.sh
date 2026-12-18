#!/bin/bash
# Local disposable recovery rehearsal. No production credentials.
set -euo pipefail
umask 077
dst=drill_$(openssl rand -hex 8)
dir=$(mktemp -d ./.drill-XXXXXX)
export GNUPGHOME=$PWD/$dir
key=$(openssl rand -hex 32)
docker exec rollcall-db createdb -U postgres "$dst"
trap 'docker exec rollcall-db dropdb -U postgres "$dst"; rm -rf "$dir"' EXIT
docker exec rollcall-db pg_dump -Fc -U postgres postgres | gpg --batch --pinentry-mode loopback --passphrase-fd 3 -c -o "$dir/backup.gpg" 3<<<"$key"
gpg --batch --pinentry-mode loopback --passphrase-fd 3 -d "$dir/backup.gpg" 3<<<"$key" | docker exec -i rollcall-db pg_restore -e -U postgres -d "$dst"
fingerprint(){
 docker exec rollcall-db psql -U postgres -d "$1" -At -c 'copy (select * from records order by meeting,student) to stdout' | sha256sum
}
test "$(fingerprint postgres)" = "$(fingerprint "$dst")"
echo 'Restored attendance records match.'
