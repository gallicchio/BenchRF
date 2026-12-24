#!/bin/sh
# Start one outside reviewer with GitHub's Copilot CLI, held to its own directory. After CostasLink-FMC's script of 2026-12-16.
#
#   design_reviews/start_reviewer.sh <Copilot model id> <Model-Version> [reasoning effort, default high] [most AI credits]
#   e.g. design_reviews/start_reviewer.sh gpt-6.3-astra GPT-6.3-Astra max 5000
#        design_reviews/start_reviewer.sh moonshotai/kimi-k3.1-pro:floor Kimi-K3.1-Pro max
#
# - A model id with a slash is OpenRouter's (tested with Kimi K3.1 Pro, 2026-12-23): same program and sandbox, paid from OpenRouter's prepaid credits with the
#   key in ~/.config/openrouter/key (mode 600). ":floor" takes the cheapest host. AI credits do not cap it: the key's own limit and the deposit do.
# - It costs money: a credit is $0.01, and four reviewers at once spent a month's plan in 67 minutes. Cap each run.
# - Makes design_reviews/<date>_<Model-Version>/ and tells the model its name and that directory.
# - With --sandbox it can write only there, and has no network: neither its shell nor Copilot's web tool (tested 2026-12-23).
# - Copilot makes the project's tree and its .git writable unless each is named, by its real path, in sandbox.userPolicy.filesystem.readonlyPaths of
#   ~/.copilot/settings.json; a parent (~/pcbs) is not enough. This script refuses to start without them. KiCad, the simulation Python and
#   /usr/include (the firmware's tests) must be there too.
# - Runs at nice 19, detached. Its transcript, usage and output go to design_reviews/_runs/, which git ignores.
# - No helper agents (--excluded-tools task): BenchPower's Kimi run started five and cost $16.77 where BenchRF's cost about $9.
# - A run that stops early goes on with: copilot --resume <session id> -p "continue the review" and the same options.
set -e
[ $# -ge 2 ] || { sed -n 4,6p "$0"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd -P)
ROOT=$(dirname "$HERE")
MODEL=$1; NAME=$2; EFFORT=${3:-high}; MAXCRED=${4:-}
DATE=$(date +%F)
D=$HERE/${DATE}_$NAME
RUNS=$HERE/_runs
LOG=$RUNS/${DATE}_$NAME
python3 - "$ROOT" <<'PY' || exit 1
import json, os, sys
root = sys.argv[1]
have = json.load(open(os.path.expanduser('~/.copilot/settings.json')))['sandbox']['userPolicy']['filesystem']['readonlyPaths']
missing = [p for p in (root, root + '/.git', '/usr/include') if p not in have]
if missing: sys.exit("not started: Copilot's sandbox settings do not name as read-only: " + ', '.join(missing))
PY
case $MODEL in
*/*)
    [ -z "$MAXCRED" ] || { echo "AI credits do not cap an OpenRouter run: set the limit on its key"; exit 2; }
    KEY=$HOME/.config/openrouter/key
    [ "$(stat -c %a "$KEY" 2>/dev/null)" = 600 ] || { echo "no OpenRouter key in $KEY, or others can read it (chmod 600)"; exit 1; }
    export COPILOT_PROVIDER_BASE_URL=https://openrouter.ai/api/v1 COPILOT_PROVIDER_TYPE=openai COPILOT_PROVIDER_WIRE_API=responses
    export COPILOT_PROVIDER_API_KEY_COMMAND="cat $KEY"          # the file's name, not the key: the reviewer's shell sees these variables
    export COPILOT_PROVIDER_WIRE_MODEL=$MODEL COPILOT_PROVIDER_VISION=true
    # one host for the whole run: its cache is what makes it cheap. The id says nothing of the project; it is kept for a run that is resumed.
    mkdir -p "$RUNS"
    od -An -N16 -tx1 /dev/urandom | tr -d ' \n' > "$LOG.session-id"
    COPILOT_PROVIDER_HEADERS="x-session-id: $(cat "$LOG.session-id")"; export COPILOT_PROVIDER_HEADERS
    MODEL=${MODEL%%:*}; MODEL=${MODEL##*/}
    export COPILOT_PROVIDER_MODEL_ID=$MODEL ;;
esac
[ -e "$D" ] && { echo "$D exists: choose another name (add _r2)"; exit 1; }
mkdir -p "$D/work/big/tmp" "$RUNS"

PROMPT="You are $NAME (Copilot model id $MODEL), run through $(copilot --version | head -1) at reasoning effort $EFFORT, started $(date '+%F %H:%M %Z') \
to do an outside design review of a circuit board. Your directory was made for you: design_reviews/${DATE}_$NAME/ ($D). It is your working directory and the \
only place you can write: you run in a sandbox that makes everything else read-only and has no network, neither for your shell nor for a web tool. \
Read $HERE/DESIGN_REVIEW_PROMPT.md in full now, then do the whole review it describes. Nobody will answer questions while you work: make reasonable \
choices and record them in REPORT.md. Write each finding into REPORT.md as soon as it is verified: the run can be stopped at any moment, and only what is in \
the file counts. Keep going until every section of REPORT.md is filled."

cd "$D"
COPILOT_AUTO_UPDATE=false TMPDIR=$D/work/big/tmp EM_SCRATCH=$D/work/big/tmp MPLCONFIGDIR=$D/work/big/mpl OMP_NUM_THREADS=6 \
nohup nice -n 19 ionice -c 3 setsid copilot -p "$PROMPT" \
    --model "$MODEL" --reasoning-effort "$EFFORT" ${MAXCRED:+--max-ai-credits "$MAXCRED"} \
    --sandbox --allow-all-tools --allow-all-paths --allow-all-urls --excluded-tools task --no-ask-user --no-custom-instructions --add-dir "$ROOT" \
    --share "$LOG.session.md" --usage-output-file "$LOG.usage.json" --log-dir "$LOG.logs" \
    > "$LOG.out" 2>&1 < /dev/null &
echo $! > "$LOG.pid"
echo "started $NAME ($MODEL, effort $EFFORT): pid $(cat "$LOG.pid"), directory $D, log $LOG.out"
