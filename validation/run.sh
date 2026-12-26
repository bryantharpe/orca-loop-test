#!/usr/bin/env bash
# validation/run.sh code|judge: run one half of the check from the base checkout. The branch name picks the story.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); id=${BRANCH#floor/}
[[ $BRANCH == floor/* && $id =~ ^[a-z0-9-]+$ && -f $here/$id/story.json ]] || { echo "no story for branch $BRANCH" >&2; exit 2; }
# The branch's code runs with no network, no secrets, and nothing but its own checkout writable.
export TEST_SANDBOX="docker run --rm -i --network none --user $(id -u):$(id -g) -e HOME=/tmp -v {dir}:{dir} -w {dir} python:3.12-slim"
export JUDGE_MODEL=${JUDGE_MODEL:-claude-sonnet-5-6}
export JUDGE_CMD="claude -p --tools '' --output-format json --model $JUDGE_MODEL"
exec python3 -B "$here/validate.py" --repo . --base "$(git rev-parse HEAD)" --head "$HEAD" --story "$here/$id/story.json" --out verdict.json --only "$1"
