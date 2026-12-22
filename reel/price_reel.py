import json, sys, subprocess, math, os
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np

FONT = os.environ.get('REEL_FONT', '/home/claude/fonts3/ReelArabic.ttf')
W, H, FPS = 1080, 1920, 30
_fc = {}
def F(s):
    if s not in _fc:
        _fc[s] = ImageFont.truetype(FONT, s, layout_engine=ImageFont.Layout.RAQM)
    return _fc[s]

YEL = (255, 196, 20, 255); WHITE = (255, 255, 255, 255); GREY = (190, 200, 215, 255)
RED = (229, 57, 53, 255); GREEN = (46, 160, 67, 255); NEUT = (120, 130, 145, 255)
NAVY = (10, 24, 52, 255)


MONTHS = ['كانون الثاني', 'شباط', 'آذار', 'نيسان', 'أيار', 'حزيران', 'تموز', 'آب', 'أيلول', 'تشرين الأول', 'تشرين الثاني', 'كانون الأول']
DAYS = ['الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد']
PHONE = '03 562 534'

def date_ar(iso):
    import datetime
    d = datetime.date.fromisoformat(iso)
    return f"{DAYS[d.weekday()]} {d.day} {MONTHS[d.month - 1]}", d.month

def amount_ar(n):
    k = abs(n) // 1000
    if k == 1: return 'ألف'
    if k == 2: return 'ألفين'
    return f"{k} آلاف" if 3 <= k <= 10 else f"{k} ألف"

NAMES = {'b95': 'البنزين', 'b98': 'البنزين', 'diesel': 'المازوت', 'gas': 'الغاز'}

def auto_punch(items, month):
    """One or two short lines under the prices."""
    winter = month in (11, 12, 1, 2, 3)
    by = {it['key']: it for it in items}
    if all(it['delta'] == 0 for it in items):
        return 'ولا شي تغيّر… الأسعار متل ما هي'
    pick = [it for it in items if not (it['key'] == 'b98' and by['b95']['delta'] == it['delta'])]
    ups = sorted([it for it in pick if it['delta'] > 0], key=lambda it: -it['delta'])
    downs = sorted([it for it in pick if it['delta'] < 0], key=lambda it: it['delta'])
    if ups and downs:
        g, b = downs[0], ups[0]
        return f"الخبر المنيح: {NAMES[g['key']]} نزل {amount_ar(g['delta'])}\nوالعاطل: {NAMES[b['key']]} طلع {amount_ar(b['delta'])}"
    top = (ups or downs)[0]
    d, a = top['delta'], amount_ar(top['delta'])
    if top['key'] in ('b95', 'b98'):
        if d < 0: return f"البنزين نزل {a}… فوّل وانت مرتاح"
        if d <= 5000: return f"البنزين طلع {a} بس… ما بتفرق كتير"
        return f"البنزين طلع {a}… الله يعين"
    if top['key'] == 'diesel':
        if d < 0: return f"المازوت نزل {a}… الشتوية صارت أرحم" if winter else f"المازوت نزل {a}"
        return f"المازوت طلع {a}… الله يعين عالشتوية" if winter else f"المازوت طلع {a}"
    if d < 0: return f"الغاز نزل {a}… الطبخة صارت أرخص"
    return f"الغاز طلع {a}… الطبخة صارت أغلى"

# Light copy that changes from reel to reel (the reel comes twice a week, so it must not feel the same)
HOOKS = [
    'يلا نشوف شو عامل البنزين اليوم',
    'العدّاد عم يبرم… استنّى عليه',
    'قبل ما تفوّل، شوف هيدا',
    'شوي طالع، شوي نازل… متل العادة',
    'الأسعار الجديدة وصلت',
]
ENDINGS = [  # (big line, small line); {nxt} = next table day
    ('و{nxt}؟ الله أعلم…', 'تابعنا لتعرف أول بأول'),
    ('وانت؟ فوّلت اليوم؟', 'قلّنا بالتعليقات'),
    ('منرجع منشوف {nxt}', 'تابعنا لتعرف أول بأول'),
    ('بتفوّل اليوم ولا بتستنّى؟', 'قلّنا بالتعليقات'),
]

def copy_for(iso, cfg=None):
    import datetime
    n = datetime.date.fromisoformat(iso).toordinal()
    cfg = cfg or {}
    nxt = next_table_day(iso)
    hook = cfg.get('hook') or HOOKS[n % len(HOOKS)]
    e1, e2 = ENDINGS[(n // 3) % len(ENDINGS)]
    if nxt == 'الجدول الجاي':
        e1 = e1.replace('و{nxt}؟', 'والجاي؟').replace('{nxt}', 'الجدول الجاي')
    else:
        e1 = e1.replace('{nxt}', nxt if not e1.startswith('منرجع') else f'يوم {nxt}')
    return hook, cfg.get('end1') or e1, cfg.get('end2') or e2

def next_table_day(iso):
    import datetime
    wd = datetime.date.fromisoformat(iso).weekday()
    return {1: 'الجمعة', 4: 'الثلاثاء'}.get(wd, 'الجدول الجاي')

def captions(cfg, date_txt):
    lines = []
    for it in cfg['items']:
        d = it['delta']
        ch = f"(+{d:,})" if d > 0 else (f"(−{abs(d):,})" if d < 0 else "(ثابت)")
        lines.append(f"{it['label']}: {it['new']:,} ل.ل {ch}")
    hook, e1, e2 = copy_for(cfg['date'], cfg)
    q = f"{e1} {e2} 😄"
    punch = cfg['punch'].replace('\n', ' · ')
    fbig = (f"{hook} ⛽ طلع ولا نزل؟ أسعار المحروقات، {date_txt}\n{q}\n\n" + "\n".join(lines) +
            f"\n\n{punch}\nمازوت تدفئة وغاز مع توصيل: {PHONE}\n📍 محطة A.Petroleum · IPT المنية\n\n#أسعار_المحروقات #المنية #لبنان #بنزين")
    tt = (f"{hook} ⛽ طلع ولا نزل؟ أسعار المحروقات {date_txt} · " + " | ".join(lines) + f" · {q} #أسعار_المحروقات #لبنان #المنية #بنزين")
    return fbig, tt


# ---------- audio assets (Pixabay, free licence, not Content ID registered) ----------
TRACKS = [  # (name, url, second of the beat drop). The drop is placed on the first price landing.
    ('arabic-trap', 'https://cdn.pixabay.com/download/audio/2023/01/03/audio_0a4002f335.mp3?filename=kontraa-kathmandu-arabic-trap-music-132034.mp3', 34.32),
    ('drift-phonk', 'https://cdn.pixabay.com/download/audio/2026/11/07/audio_359bd00632.mp3?filename=sub_clair-drift-phonk-instrumental-633169.mp3', 12.04),
]
SFX_CLICK = ('https://cdn.pixabay.com/download/audio/2022/03/14/audio_c9af7a08eb.mp3?filename=freesound_community-gas-station-pump-and-nozzle-sounds-70597.mp3', 25.08, 0.32)
SFX_ROLL = ('https://cdn.pixabay.com/download/audio/2022/03/15/audio_49d5f196ba.mp3?filename=freesound_community-old-gas-pump-72520.mp3', 2.0, 4.0)

def _get(url, path):
    import os
    if os.path.exists(path) and os.path.getsize(path) > 10000: return True
    r = subprocess.run(['curl', '-sS', '-m', '90', '-o', path, '-w', '%{http_code}', url], capture_output=True, text=True)
    return r.stdout.strip() == '200' and os.path.getsize(path) > 10000

def prepare_audio(cfg, workdir=os.environ.get('REEL_AUDIO_DIR', '/home/claude/price/audio'), dur=8.0, first_land=1.4):
    """Downloads (once) and cuts the music bed and the nozzle click. Returns False if anything fails (reel stays silent)."""
    import os
    os.makedirs(workdir, exist_ok=True)
    try:
        name, url, drop = next(t for t in TRACKS if t[0] == cfg.get('track', TRACKS[0][0]))
        src = f'{workdir}/{name}.mp3'
        if not _get(url, src): print('audio skipped: music download failed'); return False
        cu, cs, cd = SFX_CLICK
        have_click = _get(cu, f'{workdir}/click_src.mp3')
        run = lambda a: subprocess.run(['ffmpeg', '-v', 'error', '-y'] + a, check=True)
        st = max(0.0, drop - first_land)
        run(['-ss', f'{st:.3f}', '-t', str(dur + 0.5), '-i', src, '-af', 'loudnorm=I=-15:TP=-1.5', '-ar', '48000', '-ac', '2', f'{workdir}/music_seg.wav'])
        cfg['music'] = f'{workdir}/music_seg.wav'; cfg['music_start'] = 0
        if have_click:
            run(['-ss', str(cs), '-t', str(cd), '-i', f'{workdir}/click_src.mp3', '-af', 'afade=t=out:st=0.2:d=0.12,loudnorm=I=-14:TP=-2', '-ar', '48000', '-ac', '2', f'{workdir}/click.wav'])
            cfg['sfx_land'] = f'{workdir}/click.wav'
        cfg['track_used'] = name
        return True
    except Exception as e:
        print('audio skipped:', e); return False

def ease(x):
    x = min(max(x, 0.0), 1.0); return 1 - (1 - x) ** 3

def fmt(n): return f"{n:,}"

def thousands_ar(n):
    k = n // 1000
    return f"{k} آلاف" if 3 <= k <= 10 else f"{k} ألف"

def text_img(text, size, fill, stroke=0, sfill=(0, 0, 0, 255), shadow=True, direction='rtl'):
    f = F(size)
    l, t, r, b = f.getbbox(text, stroke_width=stroke, direction=direction)
    pad = 24
    im = Image.new('RGBA', (r - l + 2 * pad, b - t + 2 * pad), (0, 0, 0, 0))
    if shadow:
        sh = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).text((pad - l, pad - t + 5), text, font=f, fill=(0, 0, 0, 170), stroke_width=stroke + 2, stroke_fill=(0, 0, 0, 170), direction=direction)
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(6)))
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=fill, stroke_width=stroke, stroke_fill=sfill, direction=direction)
    return im, pad

def background():
    y = np.linspace(0, 1, H)[:, None]
    top = np.array([6, 16, 38]); bot = np.array([12, 42, 92])
    g = top + (bot - top) * y
    g = np.repeat(g[:, None, :], W, axis=1).reshape(H, W, 3)
    xx = np.linspace(-1, 1, W)[None, :]; yy = np.linspace(-1, 1, H)[:, None]
    vig = 1 - 0.25 * (xx ** 2 + 0.6 * yy ** 2)
    g = g * vig[..., None]
    # soft yellow glow behind title
    d = np.sqrt(((np.arange(W)[None, :] - W / 2) / 520.0) ** 2 + ((np.arange(H)[:, None] - 330) / 260.0) ** 2)
    glow = np.clip(1 - d, 0, 1) ** 2 * 38
    g[..., 0] += glow; g[..., 1] += glow * 0.75
    return Image.fromarray(np.clip(g, 0, 255).astype(np.uint8)).convert('RGBA')

def rounded(size, r, fill, outline=None):
    im = Image.new('RGBA', size, (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], r, fill=fill, outline=outline, width=3 if outline else 0)
    return im

# ---------- odometer ----------
class Odo:
    def __init__(self, size, color):
        f = F(size)
        self.cw = max(f.getbbox(str(d))[2] - f.getbbox(str(d))[0] for d in range(10)) + 6
        asc, desc = f.getmetrics()
        bb = f.getbbox('0123456789')
        self.top = bb[1] - 6; self.ch = bb[3] - bb[1] + 12
        self.strip = Image.new('RGBA', (self.cw, self.ch * 11), (0, 0, 0, 0))
        d = ImageDraw.Draw(self.strip)
        for i in range(11):
            s = str(i % 10); w = f.getbbox(s)[2] - f.getbbox(s)[0]
            d.text(((self.cw - w) / 2 - f.getbbox(s)[0], i * self.ch - self.top), s, font=f, fill=color)
        cb = f.getbbox(',')
        self.comma = Image.new('RGBA', (cb[2] - cb[0] + 6, self.ch + 40), (0, 0, 0, 0))
        ImageDraw.Draw(self.comma).text((3 - cb[0], -self.top), ',', font=f, fill=color)
    def width(self, s):
        return sum(self.cw if c.isdigit() else self.comma.width for c in s)
    def draw(self, canvas, x0, y0, s, wheels):
        lay = Image.new('RGBA', (self.width(s), self.ch), (0, 0, 0, 0))
        self._draw(lay, 0, 0, s, wheels)
        if not hasattr(self, 'mask') or self.mask.shape[0] != self.ch:
            v = np.ones(self.ch); f = int(self.ch * 0.2)
            v[:f] = np.linspace(0, 1, f); v[-f:] = np.linspace(1, 0, f)
            self.mask = v
        a = np.array(lay); a[..., 3] = (a[..., 3] * self.mask[:, None]).astype(np.uint8)
        canvas.alpha_composite(Image.fromarray(a), (x0, y0))
        x = x0
        for c in s:
            if c.isdigit(): x += self.cw
            else: canvas.alpha_composite(self.comma, (x, y0)); x += self.comma.width
    def _draw(self, canvas, x, y, s, wheels):
        k = 0
        for c in s:
            if c.isdigit():
                w = wheels[k] % 10.0; k += 1
                yy = int(round(w * self.ch))
                canvas.alpha_composite(self.strip.crop((0, yy, self.cw, yy + self.ch)), (x, y))
                x += self.cw
            else:
                x += self.comma.width

def wheel_path(a, b, cycles, up):
    if up: return lambda e: a + ((b - a) % 10 + 10 * cycles) * e
    return lambda e: a - ((a - b) % 10 + 10 * cycles) * e

def _fade(img, k):
    if k >= 1: return img
    a = np.array(img); a[..., 3] = (a[..., 3] * max(0.0, k)).astype(np.uint8); return Image.fromarray(a)

def _scale(img, sc):
    if abs(sc - 1) < 0.004: return img
    return img.resize((max(1, int(img.width * sc)), max(1, int(img.height * sc))), Image.BILINEAR)

def _pop(x):
    """0..1 -> scale with a small overshoot (1.12 then settle at 1)."""
    x = min(max(x, 0.0), 1.0)
    return 0.6 + 0.4 * x + 0.12 * math.sin(math.pi * x) if x < 1 else 1.0

def triangle(size, color, up):
    im = Image.new('RGBA', (size, size), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    pts = [(size * 0.08, size * 0.85), (size * 0.92, size * 0.85), (size * 0.5, size * 0.12)] if up else \
          [(size * 0.08, size * 0.15), (size * 0.92, size * 0.15), (size * 0.5, size * 0.88)]
    d.polygon(pts, fill=color); return im

def build(cfg, out):
    date_txt, month = date_ar(cfg['date'])
    cfg.setdefault('punch', auto_punch(cfg['items'], month))
    cfg.setdefault('cta', 'مازوت تدفئة وغاز مع توصيل:')
    cfg.setdefault('cta_num', PHONE)
    bg = background()
    items = cfg['items']
    # ---- layout: everything above the platforms' buttons (bottom ~350 px)
    RX0, RX1, RH, RY0, GAP = 60, 960, 140, 505, 14
    odo = Odo(74, YEL)
    rows = []
    for i, it in enumerate(items):
        new, delta = it['new'], it['delta']; old = new - delta
        sn, so = fmt(new), fmt(old)
        if len(so) != len(sn): so = sn
        panel = rounded((RX1 - RX0, RH), 30, (255, 255, 255, 22), outline=(255, 255, 255, 40))
        lab, p = text_img(it['label'], 52, WHITE, stroke=2)
        panel.alpha_composite(lab, (panel.width - lab.width + p - 32, 16 - p + 4))
        sub, p = text_img(it['sub'], 30, GREY, shadow=False)
        panel.alpha_composite(sub, (panel.width - sub.width + p - 34, 86 - p))
        if delta > 0: col, up = RED, True
        elif delta < 0: col, up = GREEN, False
        else: col, up = NEUT, None
        ctext = fmt(abs(delta)) if delta else 'ثابت'
        ct, p = text_img(ctext, 36, WHITE, shadow=False, direction=('ltr' if delta else 'rtl'))
        cwid = ct.width - 2 * p + (66 if delta else 40)
        chip = rounded((cwid, 64), 32, col)
        if delta:
            chip.alpha_composite(triangle(30, WHITE, up), (14, 17))
            chip.alpha_composite(ct, (50 - p, 32 - ct.height // 2))
        else:
            chip.alpha_composite(ct, ((cwid - ct.width) // 2, 32 - ct.height // 2))
        flash = rounded((RX1 - RX0, RH), 30, (0, 0, 0, 0), outline=col[:3] + (255,))
        ll, p2 = text_img('ل.ل', 30, GREY, shadow=False)
        rows.append(dict(panel=panel, chip=chip, flash=flash, ll=(ll, p2), s=sn,
                         dold=[int(c) for c in so if c.isdigit()], dnew=[int(c) for c in sn if c.isdigit()],
                         up=(delta >= 0), y=RY0 + i * (RH + GAP)))
    # ---- timing: every counter spins from the first frame; they stop one by one on the beat
    BEAT = cfg.get('beat', 0.71)
    L0 = cfg.get('first_land', 1.4)
    lands = [L0 + BEAT * i for i in range(len(rows))]
    T_PUNCH = lands[-1] + 0.4
    T_Q = T_PUNCH + 0.75
    T_CTA = T_Q + 0.45
    DUR = cfg.get('duration', 8.0)
    # ---- texts
    hook_txt, end1, end2 = copy_for(cfg['date'], cfg)
    hook, hp = text_img(hook_txt, 56, YEL, stroke=2)
    title, tp = text_img(cfg.get('title', 'طلع ولا نزل؟'), 118, WHITE, stroke=3)
    up_t, dn_t = triangle(70, RED, True), triangle(70, GREEN, False)
    dt, dp = text_img(f'أسعار المحروقات · {date_txt}', 40, NAVY, shadow=False)
    datechip = rounded((dt.width - 2 * dp + 64, 68), 34, YEL)
    datechip.alpha_composite(dt, ((datechip.width - dt.width) // 2, (68 - dt.height) // 2))
    plines = cfg['punch'].split('\n')
    pims = [text_img(l, 46, NAVY, shadow=False) for l in plines]
    pw = min(max(im.width - 2 * pp for im, pp in pims) + 80, 980); ph = 30 + 62 * len(pims)
    punch = rounded((pw, ph), 28, YEL)
    for j, (im, pp) in enumerate(pims):
        punch.alpha_composite(im, ((pw - im.width) // 2, 15 + 62 * j + (62 - im.height) // 2))
    q1, q1p = text_img(end1, 60, WHITE, stroke=3)
    q2, q2p = text_img(end2, 42, YEL, stroke=2)
    cta, cp = text_img(cfg['cta'], 36, WHITE, stroke=2)
    if cfg.get('cta_num'):
        num, npd = text_img(cfg['cta_num'], 36, YEL, stroke=2, direction='ltr')
        wa, wn = cta.width - 2 * cp, num.width - 2 * npd
        comb = Image.new('RGBA', (wa + wn + 18 + 2 * cp, max(cta.height, num.height)), (0, 0, 0, 0))
        comb.alpha_composite(num, (cp - npd, (comb.height - num.height) // 2))
        comb.alpha_composite(cta, (wn + 18, (comb.height - cta.height) // 2))
        cta = comb
    brand, bp = text_img(cfg.get('brand', 'A.Petroleum'), 36, GREY, stroke=1, direction='ltr')
    PY = RY0 + len(rows) * (RH + GAP) + 4
    QY = PY + ph + 36

    def spin(t, land, dist, dd=0.32, lead=0.12):
        """Constant fast spin, then a short brake that stops exactly at `land`. Already moving on frame 0."""
        t = t + lead; land = land + lead
        if t >= land: return dist
        v = dist / (land - dd / 2)
        if t <= land - dd: return v * t
        return dist - v * (land - t) ** 2 / (2 * dd)

    def wheels_for(r, i, t):
        n = len(r['dnew']); out_w = []
        for k in range(n):
            a0, b0 = r['dold'][k], r['dnew'][k]
            land = lands[i] - 0.04 * (n - 1 - k)          # left digits stop a hair earlier
            cyc = 3 + i + (k % 2)
            dist = ((b0 - a0) % 10 if r['up'] else (a0 - b0) % 10) + 10 * cyc
            pos = spin(t, land, dist)
            out_w.append(a0 + pos if r['up'] else a0 - pos)
        return out_w

    def frame(t):
        im = bg.copy()
        im.alpha_composite(brand, (W // 2 - brand.width // 2, 150 - bp))
        # hook line: on screen from the first frame, leaves when the first price stops
        hk = 1.0 if t < lands[0] else 1 - (t - lands[0]) / 0.3
        if hk > 0:
            im.alpha_composite(_fade(hook, hk), (W // 2 - hook.width // 2, 238 - hook.height // 2))
        # title, with the two arrows blinking until the first price stops
        tsc = 1.0 + (0.04 * math.sin(t * 2 * math.pi / BEAT) if t < lands[0] else 0)
        ti = _scale(title, tsc)
        im.alpha_composite(ti, (W // 2 - ti.width // 2, 345 - ti.height // 2))
        if t < lands[0] + 0.2:
            ph_ = int(t / (BEAT / 2)) % 2
            k = 1.0 if t < lands[0] else 1 - (t - lands[0]) / 0.2
            half = (title.width - 2 * tp) // 2 + 70
            im.alpha_composite(_fade(up_t, k * (1.0 if ph_ == 0 else 0.3)), (W // 2 + half - 35, 345 - 35))
            im.alpha_composite(_fade(dn_t, k * (1.0 if ph_ == 1 else 0.3)), (W // 2 - half - 35, 345 - 35))
        im.alpha_composite(datechip, (W // 2 - datechip.width // 2, 430))
        for i, r in enumerate(rows):
            im.alpha_composite(r['panel'], (RX0, r['y']))
            fl = (t - lands[i]) / 0.35
            if 0 <= fl < 1:
                im.alpha_composite(_fade(r['flash'], 1 - fl), (RX0, r['y']))
            nw = odo.width(r['s']); x0 = RX1 - 240 - nw
            odo.draw(im, x0, r['y'] + (RH - odo.ch) // 2 - 4, r['s'], wheels_for(r, i, t))
            ll, p2 = r['ll']
            im.alpha_composite(ll, (x0 - (ll.width - 2 * p2) - 12 - p2, r['y'] + RH // 2 + 6 - p2))
            ce = (t - lands[i]) / 0.2
            if ce > 0:
                ch = _scale(r['chip'], _pop(ce))
                cx = RX0 + 28 + r['chip'].width // 2; cy = r['y'] + RH // 2
                im.alpha_composite(_fade(ch, min(1, ce * 2)), (cx - ch.width // 2, cy - ch.height // 2))
        pe = (t - T_PUNCH) / 0.25
        if pe > 0:
            pu = _scale(punch, _pop(pe))
            im.alpha_composite(_fade(pu, min(1, pe * 2)), (W // 2 - pu.width // 2, PY + ph // 2 - pu.height // 2))
        qe = (t - T_Q) / 0.25
        if qe > 0:
            a1 = _scale(q1, _pop(qe))
            im.alpha_composite(_fade(a1, min(1, qe * 2)), (W // 2 - a1.width // 2, QY + 40 - a1.height // 2))
            im.alpha_composite(_fade(q2, min(1, qe * 2)), (W // 2 - q2.width // 2, QY + 118 - q2.height // 2))
            bob = int(8 * math.sin((t - T_Q) * 2 * math.pi / BEAT))
            arr = triangle(40, YEL, False)
            im.alpha_composite(_fade(arr, min(1, qe * 2)), (W // 2 - 20, QY + 160 + bob))
        cte = (t - T_CTA) / 0.3
        if cte > 0:
            im.alpha_composite(_fade(cta, min(1, cte)), (W // 2 - cta.width // 2, QY + 226 - cp))
        return im.convert('RGB')

    if out.endswith('.png'):
        for tt in cfg.get('stills', [0.0, 1.0, 2.5, 5.5]):
            frame(tt).save(out.replace('.png', f'_{tt}.png'))
        return
    vtmp = out + '.video.mp4'
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', vtmp], stdin=subprocess.PIPE)
    for fi in range(int(DUR * FPS)):
        p.stdin.write(frame(fi / FPS).tobytes())
    p.stdin.close(); p.wait()
    if cfg.get('audio') == 'auto' and not cfg.get('music'):
        prepare_audio(cfg, dur=DUR, first_land=lands[0])
    inputs, parts, labels = [], [], []
    if cfg.get('music'):
        inputs += ['-i', cfg['music']]
        parts.append(f"[0:a]atrim=0:{DUR},asetpts=PTS-STARTPTS,afade=t=in:d=0.05,afade=t=out:st={DUR-0.6}:d=0.6,volume={cfg.get('music_vol', 1.0)}[m]")
        labels.append('[m]')
    if cfg.get('sfx_land'):
        base = len(inputs) // 2
        for j, tl in enumerate(lands):
            inputs += ['-i', cfg['sfx_land']]
            parts.append(f"[{base + j}:a]adelay={int(tl*1000)}|{int(tl*1000)},volume={cfg.get('click_vol', 0.35)}[s{j}]")
            labels.append(f'[s{j}]')
    if parts:
        fc = ';'.join(parts) + ';' + ''.join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,atrim=0:{DUR},aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        import re as _re
        fc2 = _re.sub(r'\[(\d+):a\]', lambda m_: f'[{int(m_.group(1)) + 1}:a]', fc)
        cmd = ['ffmpeg', '-v', 'error', '-y', '-i', vtmp] + inputs + ['-filter_complex', fc2, '-map', '0:v', '-map', '[a]',
               '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-t', str(DUR), '-movflags', '+faststart', out]
    else:
        cmd = ['ffmpeg', '-v', 'error', '-y', '-i', vtmp, '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-map', '0:v', '-map', '1:a',
               '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-t', str(DUR), '-movflags', '+faststart', out]
    subprocess.run(cmd, check=True)
    import os; os.remove(vtmp)
    fbig, tt = captions(cfg, date_txt)
    open(out.rsplit('.', 1)[0] + ' - caption FB IG.txt', 'w').write(fbig)
    open(out.rsplit('.', 1)[0] + ' - caption TikTok.txt', 'w').write(tt)

if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1])); build(cfg, sys.argv[2])
