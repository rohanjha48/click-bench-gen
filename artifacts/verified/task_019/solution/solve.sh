#!/bin/bash
set -euo pipefail
cd /app
patch -p1 --batch --no-backup-if-mismatch -i /solution/solution.patch
