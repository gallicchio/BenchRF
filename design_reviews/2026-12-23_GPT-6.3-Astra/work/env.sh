# Source from the review directory before running the checks.
export D="$PWD" TMPDIR="$PWD/work/big/tmp" EM_SCRATCH="$PWD/work/big/tmp"
export OMP_NUM_THREADS=6 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export XDG_CACHE_HOME="$D/work/big/cache" XDG_CONFIG_HOME="$D/work/big/config" XDG_DATA_HOME="$D/work/big/data"
export PYTHONDONTWRITEBYTECODE=1 PATH="/usr/bin:$PATH"
export EM="$HOME/.local/micromamba/envs/em/bin/python" K="$HOME/.local/kicad10/AppDir/AppRun"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
job() (
    local cmd="$*"
    printf '%s %s\n' "$BASHPID" "${cmd/#$HOME\//\~/}" >> "$D/work/pids.txt"
    exec nice -n 19 ionice -c 3 taskset -c 0-5 "$@"
)
pdf() (
    # Arguments: unambiguous prefix of a local PDF, then optional first/last pages.
    local files=("$D/project/datasheets/$1"*.pdf)
    if [ -f "$D/project/datasheets/$1.pdf" ]; then files=("$D/project/datasheets/$1.pdf"); fi
    if [ "${#files[@]}" != 1 ]; then printf '%s\n' "${files[@]}" >&2; return 2; fi
    shift
    if [ "$#" -gt 0 ]; then set -- -f "$1" -l "${2:-$1}"; fi
    pdftotext -layout "$@" "${files[0]}" - | sed -E 's/  +/ /g; s/^ //; /^$/d'
)
