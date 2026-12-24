/* democard.c -- the title card before each scene of a demo on the target.
 *
 *     DEMOCARD file.DAT ID         card, about 8 s, then what to look at or
 *                                  listen for, very large, 5 s;
 *                                  exit 0 play it, 1 skip it (first card only)
 *     DEMOCARD file.DAT ID /END    the scene is over: one log line, no card
 *     DEMOCARD file.DAT ID /NEXT   "restarting, next is ID"; stays on screen
 *     DEMOCARD file.DAT ID /LAST   the end card (ID is the last scene shown)
 *     DEMOCARD file.DAT ID /MISSING  its program is not on the card; exit 1
 *     DEMOCARD file.DAT ID /CLOCK  CLOCKOK said no: red card, stays on screen
 *     DEMOCARD file.DAT ID /PROBE  read the hardware, print it, no card
 *
 * Exit 2: the file or the ID could not be read. A batch tests ERRORLEVEL 1,
 * so that skips the scene too.
 *
 * harness/vcctrl-demo writes the .DAT and the batches and has checked every
 * length. This only reads the machine, compares, draws and logs.
 *
 * THE HARDWARE LINES ARE READ HERE, NOW. A demo card that repeats what the
 * list says would show the wrong card's name on the evening somebody forgot
 * to swap it, and the owner's note would then be filed under it.
 *   CPU    CPUID. No clock speed: RDTSC hangs this machine under EMM386.
 *   VIDEO  PCI IDs, not the VBE text (UniVBE hides the chip). A card and the
 *          onboard chip can both answer; the one that is switched on counts,
 *          and if both are, the one the video BIOS at C000 belongs to.
 *   SOUND  the boot profile (CONFIG=), and the device has to answer too.
 *
 * Text mode, 40 columns: readable from a chair. The capture stick cannot lock
 * to it (70 Hz); the room camera and the owner can see it.
 *
 * The probes are those of the sibling dinspect repo, cut to what a card needs.
 * Build: make demo (Open Watcom, 16-bit; democpu.c needs -5 for CPUID).
 */
#include <conio.h>
#include <dos.h>
#include <i86.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "democpu.h"

#define COLS 40
#define ROWS 25
#define CARD_S 8
#define CUE_S 5
#define LOGFILE "C:\\XFER\\OUT\\DEMO.LOG"
#define POLLS 60000U

#define WHITE 0x0F
#define GREY 0x07
#define YELLOW 0x0E
#define GREEN 0x0A
#define RED 0x4F

static char sec[14][64];    /* the values of this ID's section, by index */
static const char *keys[] = {"title", "scene", "note", "music", "profile",
                             "cpu", "video", "sound", "note2"};
enum {TITLE, SCENE, NOTE, MUSIC, PROFILE, CPU, VIDEO, SOUND, NOTE2, NKEYS};

/* what the machine says: a word to compare, and a line to show */
static char tok[3][16], line[3][COLS + 1];
enum {T_CPU, T_VIDEO, T_SOUND};

/* 5x7 capitals, one byte per row, bit 4 the left column */
static const unsigned char font[26][7] = {
    {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {15,16,16,16,16,16,15},
    {30,17,17,17,17,17,30}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16},
    {15,16,16,19,17,17,15}, {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14},
    {7,2,2,2,2,18,12},      {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17}, {17,25,21,19,17,17,17}, {14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17},
    {15,16,16,14,1,1,30},   {31,4,4,4,4,4,4},       {17,17,17,17,17,17,14},
    {17,17,17,17,17,10,4},  {17,17,17,21,21,27,17}, {17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4},     {31,1,2,4,8,16,31}};

/* ---- the file ---------------------------------------------------------- */

static int read_section(const char *path, const char *id)
{
    char buf[96], *eq;
    int in = 0, found = 0, k;
    FILE *f = fopen(path, "r");

    if (!f)
        return 0;
    while (fgets(buf, sizeof buf, f)) {
        buf[strcspn(buf, "\r\n")] = 0;
        if (buf[0] == '[') {
            in = !strncmp(buf + 1, id, 4) && buf[5] == ']';
            found |= in;
            continue;
        }
        if (!in || (eq = strchr(buf, '=')) == NULL)
            continue;
        *eq = 0;
        for (k = 0; k < NKEYS; k++)
            if (!strcmp(buf, keys[k])) {
                strncpy(sec[k], eq + 1, sizeof sec[k] - 1);
                break;
            }
    }
    fclose(f);
    return found;
}

/* Is `word` one of the '/'-separated words of `want`? Empty: anything goes. */
static int matches(const char *want, const char *word)
{
    size_t n = strlen(word), l;

    if (!*want)
        return 1;
    while (*want) {
        l = strcspn(want, "/");
        if (n && l == n && !strncmp(want, word, n))
            return 1;
        want += l;
        if (*want)
            want++;
    }
    return 0;
}

/* ---- the machine -------------------------------------------------------- */

static void probe_cpu(void)
{
    unsigned family, model;
    char vendor[13];

    if (!cpu_id(vendor, &family, &model)) {
        strcpy(tok[T_CPU], "NOCPUID");
        strcpy(line[T_CPU], "486 OR OLDER, NO CPUID");
        return;
    }
    if (family == 5 && model == 3 && !strcmp(vendor, "GenuineIntel")) {
        strcpy(tok[T_CPU], "PODP5");
        strcpy(line[T_CPU], "PENTIUM OVERDRIVE");
    } else if (family == 5) {
        strcpy(tok[T_CPU], "P5");
        sprintf(line[T_CPU], "PENTIUM CLASS, MODEL %u", model);
    } else if (family == 4 && (model == 3 || model == 7)) {
        strcpy(tok[T_CPU], "486DX2");
        strcpy(line[T_CPU], "486DX2");
    } else if (family == 4 && (model == 8 || model == 9)) {
        strcpy(tok[T_CPU], "486DX4");
        strcpy(line[T_CPU], "486DX4");
    } else if (family == 4) {
        strcpy(tok[T_CPU], "486");
        sprintf(line[T_CPU], "486, MODEL %u", model);
    } else {
        sprintf(tok[T_CPU], "F%uM%u", family, model);
        sprintf(line[T_CPU], "CPU FAMILY %u, MODEL %u", family, model);
    }
}

static unsigned pci_word(unsigned bdf, unsigned reg)
{
    union REGS r;

    r.x.ax = 0xB109;
    r.x.bx = bdf;
    r.x.di = reg;
    int86(0x1A, &r, &r);
    return (r.x.cflag || r.h.ah) ? 0xFFFFU : r.x.cx;
}

/* The IDs in the video BIOS ROM's own PCI header, 0 if it has none. */
static unsigned long rom_ids(void)
{
    unsigned char __far *rom = (unsigned char __far *)MK_FP(0xC000, 0);
    unsigned p;

    if (rom[0] != 0x55 || rom[1] != 0xAA)
        return 0;
    p = *(unsigned __far *)(rom + 0x18);
    if (p > 0x7FF0U || rom[p] != 'P' || rom[p + 1] != 'C' ||
        rom[p + 2] != 'I' || rom[p + 3] != 'R')
        return 0;
    return ((unsigned long)*(unsigned __far *)(rom + p + 4) << 16) |
           *(unsigned __far *)(rom + p + 6);
}

static unsigned vbe_kb(void)
{
    static char buf[512];
    union REGS r;
    struct SREGS s;

    segread(&s);
    s.es = s.ds;
    memcpy(buf, "VBE2", 4);
    r.x.ax = 0x4F00;
    r.x.di = (unsigned)buf;
    int86x(0x10, &r, &r, &s);
    if (r.x.ax != 0x004F || memcmp(buf, "VESA", 4))
        return 0;
    return *(unsigned *)(buf + 18) * 64U;
}

static void probe_video(void)
{
    union REGS r;
    unsigned bus, last, dev, fn, fns, bdf, v, d, n_on = 0, kb;
    unsigned long on = 0, ids, rom;
    const char *name = NULL;
    char mem[12];

    r.x.ax = 0xB101;
    int86(0x1A, &r, &r);
    if (r.x.cflag || r.h.ah) {
        strcpy(tok[T_VIDEO], "NOPCI");
        strcpy(line[T_VIDEO], "UNKNOWN, NO PCI BUS");
        return;
    }
    last = r.h.cl > 7 ? 7 : r.h.cl;
    rom = rom_ids();
    for (bus = 0; bus <= last; bus++)
        for (dev = 0; dev < 32; dev++) {
            fns = 1;
            for (fn = 0; fn < fns; fn++) {
                bdf = (bus << 8) | (dev << 3) | fn;
                v = pci_word(bdf, 0);
                if (v == 0xFFFFU || !v)
                    continue;
                if (!fn && (pci_word(bdf, 0x0E) & 0x80))
                    fns = 8;
                if ((pci_word(bdf, 0x0A) >> 8) != 3)
                    continue;
                if (!(pci_word(bdf, 4) & 3))        /* switched off */
                    continue;
                d = pci_word(bdf, 2);
                ids = ((unsigned long)v << 16) | d;
                n_on++;
                if (!on || ids == rom)
                    on = ids;
            }
        }
    if (!n_on || (n_on > 1 && on != rom)) {
        strcpy(tok[T_VIDEO], n_on ? "TWO" : "NONE");
        strcpy(line[T_VIDEO], n_on ? "TWO ADAPTERS ARE ON, CANNOT TELL"
                                   : "UNKNOWN, NO PCI ADAPTER IS ON");
        return;
    }
    v = (unsigned)(on >> 16);
    d = (unsigned)on;
    if (v == 0x5333 && d == 0x5631) {
        name = "S3 VIRGE"; strcpy(tok[T_VIDEO], "VIRGE");
    } else if (v == 0x5333 && d == 0x8A01) {
        name = "S3 VIRGE/DX"; strcpy(tok[T_VIDEO], "VIRGEDX");
    } else if (v == 0x5333) {
        name = "S3"; strcpy(tok[T_VIDEO], "S3");
    } else if (v == 0x1002) {
        name = "ATI MACH64"; strcpy(tok[T_VIDEO], "MACH64");
        if (d != 0x4354 && d != 0x4758 && d != 0x4358 && d != 0x5654 &&
            d != 0x4754) {
            name = "ATI"; strcpy(tok[T_VIDEO], "ATI");
        }
    } else if (v == 0x1013) {
        name = "CIRRUS LOGIC"; strcpy(tok[T_VIDEO], "CIRRUS");
    } else {
        name = "PCI"; sprintf(tok[T_VIDEO], "%04X:%04X", v, d);
    }
    kb = vbe_kb();
    if (kb >= 1024)
        sprintf(mem, ", %u MB", kb / 1024);
    else if (kb)
        sprintf(mem, ", %u KB", kb);
    else
        mem[0] = 0;
    sprintf(line[T_VIDEO], "%s (%04X)%s", name, d, mem);
}

static int wait_bit(unsigned port, unsigned char mask, unsigned char want)
{
    unsigned i;

    for (i = 0; i < POLLS; i++)
        if ((inp(port) & mask) == want)
            return 1;
    return 0;
}

/* DSP version, major * 256 + minor, or 0: nothing answers there. */
static unsigned dsp_version(unsigned base)
{
    unsigned v;
    int i;

    outp(base + 6, 1);
    for (i = 0; i < 8; i++)
        inp(base + 0x0E);
    outp(base + 6, 0);
    if (!wait_bit(base + 0x0E, 0x80, 0x80) || inp(base + 0x0A) != 0xAA)
        return 0;
    if (!wait_bit(base + 0x0C, 0x80, 0))
        return 0;
    outp(base + 0x0C, 0xE1);
    if (!wait_bit(base + 0x0E, 0x80, 0x80))
        return 0;
    v = inp(base + 0x0A) << 8;
    if (!wait_bit(base + 0x0E, 0x80, 0x80))
        return 0;
    return v | inp(base + 0x0A);
}

static void opl_write(unsigned char reg, unsigned char val)
{
    int i;

    outp(0x388, reg);
    for (i = 0; i < 6; i++)
        inp(0x388);
    outp(0x389, val);
    for (i = 0; i < 35; i++)
        inp(0x388);
}

static int opl_there(void)
{
    unsigned a, b, i;

    opl_write(4, 0x60);
    opl_write(4, 0x80);
    a = inp(0x388);
    opl_write(2, 0xFF);
    opl_write(4, 0x21);
    for (i = 0; i < 200; i++)
        inp(0x388);
    b = inp(0x388);
    opl_write(4, 0x60);
    opl_write(4, 0x80);
    return (a & 0xE0) == 0 && (b & 0xE0) == 0xC0;
}

/* The GF1's voice select register reads back what was written. Nothing is
 * reset: PGUSINIT has set this card up for the game that follows. */
static int gus_there(unsigned base)
{
    unsigned old = inp(base + 0x102), a, b;

    outp(base + 0x102, 5);
    a = inp(base + 0x102);
    outp(base + 0x102, 10);
    b = inp(base + 0x102);
    outp(base + 0x102, old & 31);
    return (a & 31) == 5 && (b & 31) == 10;
}

static void probe_sound(void)
{
    const char *cfg = getenv("CONFIG"), *u = getenv("ULTRASND"),
               *b = getenv("BLASTER"), *p;
    unsigned base, v;

    if (!cfg)
        cfg = "?";
    if (u) {
        base = (unsigned)strtoul(u, NULL, 16);
        if (gus_there(base)) {
            strcpy(tok[T_SOUND], "GUS");
            sprintf(line[T_SOUND], "GUS AT %X (%.8s)", base, cfg);
            return;
        }
    } else if (b) {
        for (p = b; *p && *p != 'A' && *p != 'a'; p++)
            ;
        base = *p ? (unsigned)strtoul(p + 1, NULL, 16) : 0;
        v = base ? dsp_version(base) : 0;
        if (v) {
            strcpy(tok[T_SOUND], v >= 0x400 ? "SB16" : "SB");
            sprintf(line[T_SOUND], "%s, DSP %u.%02u AT %X (%.8s)",
                    v >= 0x400 ? "SB16" : "SB", v >> 8, v & 255, base, cfg);
            return;
        }
    } else if (opl_there()) {
        strcpy(tok[T_SOUND], "ADLIB");
        sprintf(line[T_SOUND], "ADLIB AT 388 (%.8s)", cfg);
        return;
    }
    strcpy(tok[T_SOUND], "NONE");
    sprintf(line[T_SOUND], "NOTHING ANSWERS (%.8s)", cfg);
}

/* ---- the screen ---------------------------------------------------------- */

static unsigned __far *vram;
static unsigned old_mode;

static void set_mode(unsigned m)
{
    union REGS r;

    r.x.ax = m;
    int86(0x10, &r, &r);
}

static void card_open(void)
{
    union REGS r;

    r.h.ah = 0x0F;
    int86(0x10, &r, &r);
    old_mode = r.h.al & 0x7F;
    set_mode(1);
    vram = (unsigned __far *)MK_FP(0xB800, 0);
    r.h.ah = 1;                                 /* no cursor */
    r.x.cx = 0x2000;
    int86(0x10, &r, &r);
}

static void put(int row, int col, unsigned char attr, const char *s)
{
    for (; *s && col < COLS; s++, col++)
        vram[row * COLS + col] = ((unsigned)attr << 8) | (unsigned char)*s;
}

static void bar(int row, unsigned char attr)
{
    int c;

    for (c = 0; c < COLS; c++)
        vram[row * COLS + c] = ((unsigned)attr << 8) | ' ';
}

/* Four letters over 38 columns and 14 rows. A pixel is a column and a half
 * wide and two rows tall, so the halves of a cell are drawn apart. */
static void big(int top, const char *id, unsigned char attr)
{
    int i, x, y, h, half;
    unsigned char on[80];

    for (y = 0; y < 7; y++) {
        memset(on, 0, sizeof on);
        for (i = 0; i < 4 && id[i] >= 'A' && id[i] <= 'Z'; i++)
            for (x = 0; x < 5; x++)
                if (font[id[i] - 'A'][y] & (16 >> x))
                    for (h = 0; h < 3; h++)
                        on[3 + i * 20 + x * 3 + h] = 1;
        for (x = 0; x < COLS; x++) {
            half = on[2 * x] | (on[2 * x + 1] << 1);
            for (h = 0; h < 2; h++)
                vram[(top + y * 2 + h) * COLS + x] =
                    ((unsigned)attr << 8) |
                    (unsigned char)("\x20\xDD\xDE\xDB"[half]);
        }
    }
}

static void hold(int seconds)
{
    unsigned long __far *ticks = (unsigned long __far *)MK_FP(0x40, 0x6C);
    unsigned long t = *ticks, n = 0;

    while (n < (unsigned long)seconds * 182UL / 10UL)
        if (*ticks != t) {      /* counts changes: right across midnight too */
            t = *ticks;
            n++;
        }
}

static void card_close(void)
{
    while (kbhit())             /* a key pressed at the card is not the game's */
        getch();
    set_mode(old_mode);
}

/* ---- the second card: 320x200, the BIOS's own 8x8 letters enlarged ------ */

static void letters(int x, int y, int scale, unsigned char colour,
                    const char *s, int n)
{
    union REGPACK r;
    const unsigned char __far *rom;
    unsigned char __far *px;
    int row, col, i;

    memset(&r, 0, sizeof r);
    r.w.ax = 0x1130;                            /* where the 8x8 font lies */
    r.h.bh = 3;
    intr(0x10, &r);
    rom = (const unsigned char __far *)MK_FP(r.w.es, r.w.bp);
    for (i = 0; i < n && s[i]; i++, x += 8 * scale)
        for (row = 0; row < 8 * scale; row++) {
            px = (unsigned char __far *)MK_FP(0xA000,
                                              (unsigned)(y + row) * 320U + x);
            for (col = 0; col < 8 * scale; col++)
                if (rom[(s[i] & 0x7F) * 8 + row / scale] & (128 >> col / scale))
                    px[col] = colour;
        }
}

/* Wraps at spaces; draws only if `draw`. Returns the number of lines, or 99
 * when a word is longer than a line. */
static int wrapped(const char *s, int cols, int scale, int top, int draw)
{
    int n, lines = 0;

    while (*s) {
        n = strlen(s);
        if (n > cols) {
            for (n = cols; n > 0 && s[n] != ' '; n--)
                ;
            if (!n)
                return 99;
        }
        if (draw)
            letters(4, top + lines * (8 * scale + 4), scale, 15, s, n);
        lines++;
        s += n;
        while (*s == ' ')
            s++;
    }
    return lines;
}

static void cue_card(const char *id)
{
    char text[130], *body;

    sprintf(text, "%s %s", sec[NOTE], sec[NOTE2]);
    body = strchr(text, ':');
    if (!body || strspn(body + 1, " ") == strlen(body + 1))
        return;
    *body++ = 0;
    body += strspn(body, " ");
    set_mode(0x13);
    letters(4, 6, 3, 14, text, 10);
    letters(252, 6, 2, 7, id, 4);
    if (wrapped(body, 13, 3, 52, 0) <= 5)
        wrapped(body, 13, 3, 52, 1);
    else
        wrapped(body, 19, 2, 52, 1);            /* 78 letters: 7 lines */
    hold(CUE_S);
}

static void log_line(const char *id, const char *what)
{
    struct dosdate_t d;
    struct dostime_t t;
    FILE *f = fopen(LOGFILE, "a");

    if (!f)
        return;
    _dos_getdate(&d);
    _dos_gettime(&t);
    fprintf(f, "%04u-%02u-%02u %02u:%02u:%02u %s %s", d.year, d.month, d.day,
            t.hour, t.minute, t.second, id, what);
    if (tok[0][0])
        fprintf(f, " cpu=%s video=%s sound=%s config=%s", tok[0], tok[1],
                tok[2], getenv("CONFIG") ? getenv("CONFIG") : "?");
    fputc('\n', f);
    fclose(f);
}

/* ---- */

static int hw_row(int row, const char *label, int t, const char *want)
{
    char buf[COLS + 24];
    int ok = matches(want, tok[t]);

    put(row, 1, GREY, label);
    if (ok) {
        put(row, 8, GREEN, line[t]);
        return 1;
    }
    bar(row, RED);
    put(row, 1, RED, label);
    sprintf(buf, "%s, NOT %.20s", tok[t], want);
    put(row, 8, RED, buf);
    return 0;
}

int main(int argc, char **argv)
{
    const char *id, *sw;
    char *cfg = getenv("CONFIG");
    union REGS r;
    int ok, gone, i;

    if (argc < 3 || strlen(argv[2]) != 4) {
        puts("DEMOCARD file.DAT ID [/END | /NEXT | /LAST | /MISSING | /CLOCK | /PROBE]");
        return 2;
    }
    id = strupr(argv[2]);
    sw = argc > 3 ? strupr(argv[3]) : "";
    if (!strcmp(sw, "/END")) {
        log_line(id, "END");
        return 0;
    }
    if (!strcmp(sw, "/CLOCK")) {        /* before the file: read nothing */
        card_open();
        for (i = 0; i < ROWS; i++)
            bar(i, RED);
        big(2, "STOP", RED);
        put(18, 1, RED, "CLOCK CHIP SILENT. TELL US.");
        put(20, 1, RED, "NOTHING MORE IS STARTED. NEXT WAS");
        put(20, 35, RED, id);
        r.h.ah = 2;             /* DOS prints its prompt below the card */
        r.h.bh = 0;
        r.x.dx = 23 << 8;
        int86(0x10, &r, &r);
        return 0;
    }
    if (!read_section(argv[1], id)) {
        printf("DEMOCARD: no %s in %s\n", id, argv[1]);
        log_line(id, "NOTREAD");
        return 2;
    }
    if (!strcmp(sw, "/NEXT")) {
        log_line(id, "NEXT");
        card_open();
        put(1, 1, WHITE, "RESTARTING. NEXT:");
        big(4, id, YELLOW);
        put(20, 1, WHITE, sec[TITLE]);
        put(22, 1, GREY, "IN ABOUT A MINUTE AND A HALF");
        r.h.ah = 2;             /* DOS prints its prompt below the card */
        r.h.bh = 0;
        r.x.dx = 23 << 8;
        int86(0x10, &r, &r);
        return 0;               /* left standing until the restart */
    }
    if (!strcmp(sw, "/LAST")) {
        log_line(id, "LAST");
        card_open();
        big(4, "DONE", GREEN);
        put(20, 1, WHITE, "THAT WAS THE LAST SCENE.");
        hold(CARD_S);
        card_close();
        return 0;
    }

    probe_cpu();
    probe_video();
    probe_sound();
    if (!strcmp(sw, "/PROBE")) {
        for (i = 0; i < 3; i++)
            printf("%s: %s\n", tok[i], line[i]);
        log_line(id, "PROBE");
        return 0;
    }

    gone = !strcmp(sw, "/MISSING");
    card_open();
    big(0, id, YELLOW);
    put(15, 1, WHITE, sec[TITLE]);
    put(16, 1, WHITE, sec[SCENE]);
    ok = hw_row(17, "CPU", T_CPU, sec[CPU]);
    ok &= hw_row(18, "VIDEO", T_VIDEO, sec[VIDEO]);
    ok &= hw_row(19, "SOUND", T_SOUND, sec[SOUND]);
    if (sec[PROFILE][0] && (!cfg || strcmp(cfg, sec[PROFILE]))) {
        ok = 0;
        bar(20, RED);
        put(20, 1, RED, "WRONG START, WANTED ");
        put(20, 21, RED, sec[PROFILE]);
    } else {
        put(20, 1, GREY, "MUSIC");
        put(20, 8, WHITE, sec[MUSIC]);
    }
    if (ok && !gone) {
        put(22, 1, YELLOW, sec[NOTE]);
        put(23, 1, YELLOW, sec[NOTE2]);
    } else {
        ok = 0;
        bar(23, RED);
        put(23, 1, RED, gone ? "THE GAME IS NOT ON THE DISK: SKIPPED"
                             : "NOT AS LISTED: THIS SCENE IS SKIPPED");
    }
    log_line(id, gone ? "MISSING" : ok ? "PLAY" : "SKIP");
    hold(CARD_S);
    if (ok)
        cue_card(id);
    card_close();
    return ok ? 0 : 1;
}
