#!/bin/sh
# Start one outside reviewer with GitHub's Copilot CLI, held to its own directory. After CostasLink-FMC's script of 2026-12-16.
#
#   design_reviews/start_reviewer.sh <Copilot model id> <Model-Version> [reasoning effort, default high] [most AI credits]
#   e.g. design_reviews/start_reviewer.sh gpt-6.3-astra GPT-6.3-Astra max 5000
#
# - It costs money: a credit is $0.01, and four reviewers at once spent a month's plan in 67 minutes. Cap each run.
# - Makes design_reviews/<date>_<Model-Version>/ and tells the model its name and that directory.
# - With --sandbox its shell can write only there, and has no network; Copilot's own web tool can read public pages. What it may read is in
#   Copilot's settings (`copilot config sandbox`): ~/pcbs, KiCad and the simulation Python must be among the read-only paths.
# - Runs at nice 19, detached. Its transcript, usage and output go to design_reviews/_runs/, which git ignores.
# - A run that stops early goes on with: copilot --resume <session id> -p "continue the review" and the same options.
set -e
[ $# -ge 2 ] || { sed -n 4,5p "$0"; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd -P)
ROOT=$(dirname "$HERE")
MODEL=$1; NAME=$2; EFFORT=${3:-high}; MAXCRED=${4:-}
DATE=$(date +%F)
D=$HERE/${DATE}_$NAME
RUNS=$HERE/_runs
LOG=$RUNS/${DATE}_$NAME
[ -e "$D" ] && { echo "$D exists: choose another name (add _r2)"; exit 1; }
mkdir -p "$D/work/big/tmp" "$RUNS"

PROMPT="You are $NAME (Copilot model id $MODEL), run through $(copilot --version | head -1) at reasoning effort $EFFORT, started $(date '+%F %H:%M %Z') \
to do an outside design review of a circuit board. Your directory was made for you: design_reviews/${DATE}_$NAME/ ($D). It is your working directory and the \
only place you can write: your shell runs in a sandbox that makes everything else read-only and has no network, but your web tool can read public pages. \
Read $HERE/DESIGN_REVIEW_PROMPT.md in full now, then do the whole review it describes. Nobody will answer questions while you work: make reasonable \
choices and record them in REPORT.md. Write each finding into REPORT.md as soon as it is verified: the run can be stopped at any moment, and only what is in \
the file counts. Keep going until every section of REPORT.md is filled."

cd "$D"
TMPDIR=$D/work/big/tmp EM_SCRATCH=$D/work/big/tmp MPLCONFIGDIR=$D/work/big/mpl OMP_NUM_THREADS=6 \
nohup nice -n 19 ionice -c 3 setsid copilot -p "$PROMPT" \
    --model "$MODEL" --reasoning-effort "$EFFORT" ${MAXCRED:+--max-ai-credits "$MAXCRED"} \
    --sandbox --allow-all-tools --allow-all-paths --allow-all-urls --no-ask-user --add-dir "$ROOT" \
    --share "$LOG.session.md" --usage-output-file "$LOG.usage.json" --log-dir "$LOG.logs" \
    > "$LOG.out" 2>&1 < /dev/null &
echo $! > "$LOG.pid"
echo "started $NAME ($MODEL, effort $EFFORT): pid $(cat "$LOG.pid"), directory $D, log $LOG.out"
