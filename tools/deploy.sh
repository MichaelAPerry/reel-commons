#!/bin/bash
# Upload dist/reel-commons to the web host over WebDAV, changed files only.
# Settings come from ~/.config/michaelperry/reel-commons-deploy.env (not in the repo):
#   DAV_URL=https://<host>:<port>/reel-commons   NETRC=<netrc file with the WebDAV login>
# Keeps a record of what was uploaded in dist/uploaded.md5 so later runs send only new or changed files.
# Never deletes anything on the server, and never uploads data/picks-*.json (the live picks belong to the server).
set -euo pipefail
. ~/.config/michaelperry/reel-commons-deploy.env
N=$NETRC
W=$DAV_URL
cd "$(dirname "$0")/../dist"
touch uploaded.md5
for d in "" s data; do curl -s --netrc-file $N -X MKCOL "$W/$d/" -o /dev/null || true; done
n=0
find reel-commons -type f ! -name 'picks-*.json' | sort | while read -r f; do
  sum=$(md5sum "$f" | cut -d' ' -f1)
  grep -qx "$sum  $f" uploaded.md5 && continue
  code=$(curl -s --netrc-file $N -T "$f" "$W/${f#reel-commons/}" -o /dev/null -w '%{http_code}')
  case $code in 200|201|204) grep -v "  $f\$" uploaded.md5 > uploaded.tmp || true; echo "$sum  $f" >> uploaded.tmp; mv uploaded.tmp uploaded.md5;;
    *) echo "FAILED $code $f"; exit 1;; esac
  n=$((n+1)); [ $((n % 100)) -eq 0 ] && echo "$n uploaded"
done
echo "upload done"
