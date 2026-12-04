#!/bin/bash
set -u
mkdir -p /logs/verifier
if [ -d /logs/artifacts/app/src ]; then
    cp -a /logs/artifacts/app/src/. /app/src/
elif [ -d /logs/artifacts/src ]; then
    cp -a /logs/artifacts/src/. /app/src/
fi
cd /app
if ! python3 -c "import click" >/dev/null 2>&1; then
    echo "import click failed" >&2
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
if ! patch -p1 --batch --no-backup-if-mismatch -i /tests/test.patch; then
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
F2P_TESTS=$(python3 -c 'import json; print(" ".join(json.load(open("/tests/fail_to_pass.json"))))')
P2P_TESTS=$(python3 -c 'import json; print(" ".join(json.load(open("/tests/pass_to_pass.json"))))')
if pytest -q $F2P_TESTS $P2P_TESTS; then
    echo 1 > /logs/verifier/reward.txt
    exit 0
else
    echo 0 > /logs/verifier/reward.txt
    exit 1
fi
