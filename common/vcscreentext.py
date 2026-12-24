"""Read a DOS text screen by matching the BIOS font, not by OCR.

Tesseract reads this console's 0 as 8 and V as U (bin/vcctrl_common's
_ocr_norm folds exist only to survive that). But a DOS screen is not
handwriting: every character is one of 256 bitmaps the video BIOS drew from
its own character generator, on a fixed grid. So read it the way it was
written: cut the frame into cells and find, for each, the glyph of that same
font it looks most like. The idea is espkvm's kvm_screentext (Apache-2.0);
this is a separate implementation, and it differs where the capture does.
espkvm hashes thresholded cells exactly, from a digital HDMI picture. This
rig's VGA is sampled by an analog capture whose clock is not the dot clock,
so the grid drifts by a dot across a row and a line down the screen, and
noise sits between strokes. So each cell is compared in GREYSCALE:
normalised (zero mean, unit length) and correlated against every glyph at
the nine one-pixel shifts around its grid position, and the best
correlation names the character.

THE FONT MUST BE THE CARD'S OWN. Measured on the MS2109 frame in
tests/fixtures (the Gateway's ATI Mach64 BIOS): every glyph that card draws the
same way as IBM's VGA ROM correlated at 0.97 or better, and every glyph it
draws differently (its N, A, R, S, T, E, K, ':', '\\', '"', '2') at 0.93 or
worse -- read as the wrong character five times out of eleven. MIN_CORR
sits in that gap, so a glyph that is not the font's own is refused rather
than misread, and a screen in a different font comes back ok=False with a
reason that says to dump that card's font (tools/fontdump) -- never as a
guess. With the card's own dump (fonts/ati_mach64_ct_8x16.bin) the same
frame reads every inked cell exactly. The capture itself was sharp: blurring the templates to "model the
analog path" lowered every exact match and made I/l and F/P near-ties.

Needs numpy and PIL. It runs on the client (the control host), where
tesseract runs today, and in the MCP server's venv on the daemon host;
vcctrld itself never loads it. Without numpy, read() says so and a caller falls back to OCR.

Reads: 80-column screens of 8x16 cells -- mode 12h (80x30 at 640x480, this
rig's console) and mode 03h at 720x400 (9-dot cells) or scaled to 640.
Blank glyphs (space, NUL, 0xFF) and a solid block have no contrast, so they
read as a space.
"""

import io
import os

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
DEFAULT_FONT = os.path.join(FONT_DIR, "ibm_vga_8x16.bin")

COLS = 80
GLYPH_W, GLYPH_H = 8, 16

# A cell whose darkest and brightest sampled dot are this close holds no ink.
INK_CONTRAST = 48
# Correlation (-1..1) the best glyph must reach to be read at all: above
# every differently-drawn glyph (<= 0.93) and below every exact one
# (>= 0.97) on the measured frame. See the module docstring.
MIN_CORR = 0.96
# How far ahead of the best DIFFERENT glyph the winner must be. I against l
# is the closest pair an exact match meets (0.994 vs ~0.968).
MIN_GAP = 0.02
# Cells correlating at least this well but under MIN_CORR look like text in
# another drawing of the font: the reason then says to dump the card's font.
FONT_HINT_CORR = 0.60
# What the inked cells of a whole screen must reach to be handed over.
ACCEPT_MIN = 0.90
UNSURE = "�"
# Shifts tried around each cell's grid position, in frame pixels.
_SHIFTS = [(dx, dy) for dy in (-1, 0, 1) for dx in (-1, 0, 1)]

# On identical drawings, prefer what a DOS screen means: printable ASCII.
_PREFER = list(range(0x20, 0x7F))


def _np():
    import numpy
    return numpy


def load_font(path=DEFAULT_FONT):
    """(codes, templates): the distinct, non-blank glyphs of a 4096-byte
    8x16 font (VGA ROM layout, MSB leftmost: what tools/fontdump writes),
    each blurred one step and normalised to zero mean and unit length."""
    np = _np()
    with open(path, "rb") as fh:
        data = fh.read()
    if len(data) != 256 * GLYPH_H:
        raise ValueError("%s: %d bytes, want %d" % (path, len(data),
                                                    256 * GLYPH_H))
    order = _PREFER + [c for c in range(256) if c not in _PREFER]
    seen, codes, rows = set(), [], []
    for code in order:
        raw = data[code * GLYPH_H:(code + 1) * GLYPH_H]
        if raw in seen:
            continue
        seen.add(raw)
        g = np.unpackbits(np.frombuffer(raw, dtype=np.uint8)).reshape(
            GLYPH_H, GLYPH_W).astype(np.float64)
        v = g.ravel()
        v = v - v.mean()
        n = np.linalg.norm(v)
        if n < 1e-9:
            continue            # blank or solid: no shape to correlate
        codes.append(code)
        rows.append(v / n)
    return codes, np.array(rows)


_FONT_CACHE = {}


def _font(path):
    if path not in _FONT_CACHE:
        _FONT_CACHE[path] = load_font(path)
    return _FONT_CACHE[path]


def _char(code):
    return bytes([code]).decode("cp437")


def _gray(image):
    from PIL import Image
    if isinstance(image, (bytes, bytearray)):
        image = Image.open(io.BytesIO(image))
    elif isinstance(image, str):
        image = Image.open(image)
    np = _np()
    # Padded by PAD so a cell on the frame's edge can still be shifted.
    return np.pad(np.asarray(image.convert("L")).astype("float64"), PAD)


PAD = 2


def _layouts(w, h):
    """(rows, cell_w, cell_h, dot_w) the frame could hold. dot_w is one
    glyph dot in frame pixels: a 9-dot cell's ninth column (a copy of the
    eighth, or blank) is never sampled."""
    sx = w / float(COLS)
    dot_w = sx / 9.0 if sx > 8.5 else sx / 8.0
    return [(30, sx, h / 30.0, dot_w), (25, sx, h / 25.0, dot_w)]


def _sample_index(sx, sy, dot_w, rows, dx, dy, w, h):
    """Frame coordinates of every glyph dot of every cell at this origin,
    (ys, xs) each shaped (rows, COLS, 16, 8), and a (rows, COLS) mask of
    cells inside the frame with a pixel to spare for the shifts."""
    np = _np()
    dot_h = sy / GLYPH_H
    r = np.arange(rows)[:, None, None, None]
    c = np.arange(COLS)[None, :, None, None]
    gy = np.arange(GLYPH_H)[None, None, :, None]
    gx = np.arange(GLYPH_W)[None, None, None, :]
    ys = np.floor(dy + r * sy + (gy + 0.5) * dot_h).astype(int)
    xs = np.floor(dx + c * sx + (gx + 0.5) * dot_w).astype(int)
    ys, xs = np.broadcast_arrays(ys, xs)
    inside = ((ys.min(axis=(2, 3)) >= 1) & (ys.max(axis=(2, 3)) < h - 1) &
              (xs.min(axis=(2, 3)) >= 1) & (xs.max(axis=(2, 3)) < w - 1))
    # (h, w are the PADDED frame's, and dx/dy include PAD.)
    return ys, xs, inside


def _phase(profile, period, blank, ink):
    """The offset, 0..period-1, of the cell grid along one axis. `profile`
    is the frame's edge energy per line; `blank` and `ink` are positions in
    a cell (fractions of it) that VGA glyphs nearly always leave empty, and
    that their strokes nearly always cross. The phase that makes the ink
    lines busiest RELATIVE to the blank ones wins. Judging the blank lines
    alone (dimmest wins) let a highlighted bar's spill pull the phase two
    lines off, because an empty screen area scores the same at every phase
    and the few text rows decide."""
    np = _np()
    n = len(profile)
    best, best_off = None, 0
    for off in range(int(round(period))):
        def mean_at(fracs):
            idx = []
            k = 0
            while off + k * period < n:
                for f in fracs:
                    y = int(off + k * period + f * period)
                    if 0 <= y < n:
                        idx.append(y)
                k += 1
            return float(np.mean(profile[idx])) if idx else 0.0
        score = mean_at(ink) - mean_at(blank)
        if best is None or score > best:
            best, best_off = score, off
    return best_off


def _inked(img, ys, xs, inside):
    """(rows, COLS) mask of cells inside the frame whose dots span
    INK_CONTRAST."""
    np = _np()
    vals = img[np.clip(ys, 0, img.shape[0] - 1),
               np.clip(xs, 0, img.shape[1] - 1)]
    span = vals.max(axis=(2, 3)) - vals.min(axis=(2, 3))
    return (span >= INK_CONTRAST) & inside


def _score_cells(img, ys, xs, rr, cc, templates):
    """For the cells (rr[i], cc[i]): (best glyph index, best correlation,
    gap to the best different glyph). Each cell is tried at every shift,
    as drawn and inverted (a highlighted bar is dark on light); per glyph
    the best of those counts."""
    np = _np()
    n = len(rr)
    best = None
    for sx, sy in _SHIFTS:
        patch = img[ys[rr, cc] + sy, xs[rr, cc] + sx].reshape(n, -1)
        patch = patch - patch.mean(axis=1, keepdims=True)
        norm = np.linalg.norm(patch, axis=1, keepdims=True)
        norm[norm < 1e-9] = 1.0
        corr = (patch / norm) @ templates.T          # (n, glyphs)
        corr = np.maximum(corr, -corr)               # inverse video too
        best = corr if best is None else np.maximum(best, corr)
    part = np.argpartition(-best, 1, axis=1)[:, :2]
    idx = np.arange(n)
    a, b = best[idx, part[:, 0]], best[idx, part[:, 1]]
    first = np.where(a >= b, part[:, 0], part[:, 1])
    top, second = np.maximum(a, b), np.minimum(a, b)
    return first, top, top - second


def read(image, font_path=DEFAULT_FONT, min_corr=MIN_CORR, min_gap=MIN_GAP,
         accept_min=ACCEPT_MIN):
    """Read a captured frame as text.

    `image`: a PIL image, JPEG bytes, or a path. Returns a dict:
      ok        True when the inked cells read at `accept_min` or better
      lines     the rows as strings, UNSURE where a cell would not read,
                trailing spaces stripped. Present even when ok is False, for
                diagnosis only -- never act on it then.
      text      the lines joined with newlines (None unless ok)
      score     read cells / inked cells
      layout    {"rows", "cell_w", "cell_h", "dx", "dy"}
      reason    why ok is False, else None
    """
    try:
        np = _np()
    except ImportError:
        return {"ok": False, "lines": [], "text": None, "score": 0.0,
                "layout": None, "reason": "numpy is not installed"}
    codes, templates = _font(font_path)
    img = _gray(image)
    h, w = img.shape[0] - 2 * PAD, img.shape[1] - 2 * PAD

    # Find the grid. The analog capture lands it lines low and a dot or two
    # sideways (the MS2109 frame: 14 lines down). The phase comes from the
    # rows and columns VGA glyphs leave empty (rows 0-1 and 14-15, column
    # 7), then a small search around it is scored on inked cells.
    # Edge energy, not brightness: an empty glyph row is uniform whether it
    # is dark (normal text) or lit (a highlighted bar), and brightness got
    # the phase wrong under a highlighted bar.
    rows_profile = np.abs(np.diff(img, axis=1)).sum(axis=1)
    cols_profile = np.abs(np.diff(img, axis=0)).sum(axis=0)
    best = None
    for rows, sx, sy, dot_w in _layouts(w, h):
        py = _phase(rows_profile[PAD:PAD + h], sy,
                    blank=(0.0, 1.0 / 16, 14.0 / 16, 15.0 / 16),
                    ink=tuple(r / 16.0 for r in range(4, 11)))
        # The last dot column of a cell is the empty one (dot 7 of 8, or of
        # a 9-dot cell's eight sampled dots).
        px = _phase(cols_profile[PAD:PAD + w], sx,
                    blank=(7.5 * dot_w / sx,),
                    ink=tuple((c + 0.5) * dot_w / sx for c in (1, 2, 5)))
        cands = set()
        for ddy in (-1, 0, 1):
            for ddx in (-1, 0, 1):
                y0 = int((py + ddy) % round(sy))
                x0 = int((px + ddx + 2) % round(sx)) - 2
                cands.add((y0, x0))
                # The same phase one cell up: a grid that starts a line or
                # two ABOVE the frame (origin -1) has the same phase as one
                # starting at 15, and only the negative one keeps row 0.
                if y0 > sy / 2:
                    cands.add((y0 - int(round(sy)), x0))
        for dy, dx in sorted(cands):
            ys, xs, inside = _sample_index(sx, sy, dot_w, rows,
                                           dx + PAD, dy + PAD,
                                           w + 2 * PAD, h + 2 * PAD)
            rr, cc = np.nonzero(_inked(img, ys, xs, inside))
            if len(rr) < 4:
                continue
            # A sample first: a frame that is not text (graphics, noise)
            # inks every cell, and scoring them all at every candidate is
            # what made a noise frame take seconds.
            _t, corr, gap = _score_cells(img, ys, xs, rr[:64], cc[:64],
                                         templates)
            if np.mean((corr >= min_corr) & (gap >= min_gap)) < 0.25:
                continue
            _t, corr, gap = _score_cells(img, ys, xs, rr, cc, templates)
            good = int(np.sum((corr >= min_corr) & (gap >= min_gap)))
            # Whole screen, and in this order: the share of inked cells
            # that read (a grid a pixel off turns a highlighted bar's
            # spaces into unreadable cells), then how many read (a grid a
            # cell low reads just as cleanly but loses the top row), then
            # whether the origin is on the frame (one a cell above it reads
            # the same but numbers every row one too high), then how well.
            s = (round(good / float(len(rr)), 3), good, dy >= 0,
                 float(np.mean(corr)))
            if best is None or s > best[0]:
                best = (s, rows, sx, sy, dot_w, dx, dy)
    if best is None:
        return {"ok": False, "lines": [], "text": None, "score": 0.0,
                "layout": None,
                "reason": "no layout reads as text (a blank or graphics "
                          "frame, or a font this file does not hold)"}

    _s, rows, sx, sy, dot_w, dx, dy = best
    ys, xs, inside = _sample_index(sx, sy, dot_w, rows, dx + PAD, dy + PAD,
                                   w + 2 * PAD, h + 2 * PAD)
    rr, cc = np.nonzero(_inked(img, ys, xs, inside))
    top, corr, gap = _score_cells(img, ys, xs, rr, cc, templates)
    grid = [[" "] * COLS for _ in range(rows)]
    read_ok = 0
    for r, c, t, k, g in zip(rr, cc, top, corr, gap):
        if k >= min_corr and g >= min_gap:
            grid[r][c] = _char(codes[t])
            read_ok += 1
        else:
            grid[r][c] = UNSURE
    lines = ["".join(row).rstrip() for row in grid]
    while lines and not lines[-1]:
        lines.pop()
    inked = len(rr)
    score = read_ok / float(inked) if inked else 0.0
    layout = {"rows": rows, "cell_w": round(sx, 3), "cell_h": round(sy, 3),
              "dx": dx, "dy": dy}
    if score < accept_min:
        reason = ("only %d of %d inked cells read (%.0f%%, need %.0f%%)"
                  % (read_ok, inked, 100 * score, 100 * accept_min))
        near = int(np.sum((corr >= FONT_HINT_CORR) & (corr < min_corr)))
        if near >= max(4, (inked - read_ok) // 2):
            reason += ("; %d cells look like text in a different drawing of "
                       "the font: dump this card's font with tools/fontdump "
                       "and add it to common/fonts" % near)
        return {"ok": False, "lines": lines, "text": None,
                "score": round(score, 3), "layout": layout,
                "reason": reason}
    return {"ok": True, "lines": lines, "text": "\n".join(lines),
            "score": round(score, 3), "layout": layout, "reason": None}


def installed_fonts(font_dir=FONT_DIR):
    """Every font in common/fonts, by path, in name order."""
    try:
        names = sorted(n for n in os.listdir(font_dir) if n.endswith(".bin"))
    except OSError:
        return []
    return [os.path.join(font_dir, n) for n in names]


def read_any(image, fonts=None, **kw):
    """read() with each font in turn; the result names the `font` it used.

    Safe to try them all: a font that is not the card's own leaves the cells
    drawn differently unread (they correlate at most ~0.93, under MIN_CORR),
    so the wrong font cannot produce a full read. Prefers a read with every
    inked cell matched, then the best acceptable one; when none is
    acceptable, returns the best refusal so its reason (and font hint) shows.
    """
    fonts = fonts or installed_fonts() or [DEFAULT_FONT]
    if not isinstance(image, (bytes, bytearray, str)):
        buf = io.BytesIO()
        image.convert("RGB").save(buf, "PNG")
        image = buf.getvalue()
    best = None
    for path in fonts:
        r = read(image, font_path=path, **kw)
        r["font"] = os.path.basename(path)
        if r["ok"] and r["score"] >= 1.0:
            return r
        key = (r["ok"], r["score"])
        if best is None or key > (best["ok"], best["score"]):
            best = r
    return best
