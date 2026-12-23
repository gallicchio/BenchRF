"""The board file read in the board's own frame (gen/rfplan.py's: x = 0 the middle, y = 0 the north edge, y down).
sim/em_lib/board_geom.py reads every board through here. After DroneChirp's tools/board_frame.py, much shortened."""

ORIGIN = (150.0, 60.0)                                  # gen/board.py: board (0, 0) on KiCad's page
COORD = ("at", "start", "end", "mid", "center", "xy")


def shift(path):
    return ORIGIN


def _move(n):
    if n and isinstance(n[0], (tuple, str)) and _head(n) in COORD and len(n) > 2:
        n[1] = ("atom", repr(round(float(n[1][1]) - ORIGIN[0], 6)))
        n[2] = ("atom", repr(round(float(n[2][1]) - ORIGIN[1], 6)))
        return
    for k in n:
        if isinstance(k, list):
            _move(k)


def _head(n):
    from sexp import head
    return head(n)


def parse(path):
    """(root, shift): every page position moved. A footprint's inside is relative to it and stays, but for its own place."""
    from sexp import parse as _parse
    root = _parse(open(path, encoding="utf-8").read())[0]
    for n in root[1:]:
        if not isinstance(n, list) or _head(n) in ("setup", "general", "layers", "net"):
            continue
        if _head(n) == "footprint":
            for k in n[1:]:
                if isinstance(k, list) and _head(k) == "at":
                    _move(k)
            continue
        _move(n)
    return root, ORIGIN
