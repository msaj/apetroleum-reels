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


# ---------- the beat map: studied once for this track, everything on screen follows it ----------
# Music: "Kathmandu" (Pixabay, free licence, not Content ID registered), 84 BPM. It is played 15/14 faster = 90 BPM,
# so one beat is exactly 20 frames and a 16th note exactly 5 frames: every event sits on a frame, with no rounding.
# Drums in each bar (measured): kick on 1, snare on 2, a dip on 3, the loudest kick on "3-and", snare on 4, kick right after.
# The track has one silent beat before its drop: the reel starts on that breath, and the first price lands on the drop.
BF = 20                                   # frames per beat
PICKUP = 1                                # beats before the drop
def fr(beat): return int(round((beat + PICKUP) * BF))
LAND_BEATS = [0, 1, 2.5, 3.5]             # prices land on: the drop, the snare, the big kick after the dip, the kick
PUNCH_BEATS = (4, 5)                      # the comment box: kick of bar 2, then its snare
END_BEATS = (6.5, 7.25)                   # closing lines: big kick after the dip, kick
CTA_BEAT = 8                              # delivery line: kick of bar 3
TOTAL_BEATS = 12                          # 3 bars = 240 frames = 8.0 s; the loop falls on the bar
ACCENTS = [(0, 1.0), (1, .45), (2.5, .9), (3, .45), (3.25, .7), (3.5, .8), (4, .9), (5, .45),
           (6.5, .9), (7, .45), (7.25, .8), (8, .9), (9, .45), (10.5, .9)]   # (beat, strength) of every drum hit

def drum(f, tau=3.0):
    """How hard the drums are hitting at frame f: jumps on every hit, then fades."""
    return sum(st * math.exp(-(f - fr(b)) / tau) for b, st in ACCENTS if f >= fr(b))

SR = 48000
SPEED = 15 / 14                           # 84 -> 90 BPM
AUDIO_LAG = 0.011                         # sound lands a third of a frame after the picture: the eye and ear read it as one event
TRACK = ('arabic-trap', 'https://cdn.pixabay.com/download/audio/2023/01/03/audio_0a4002f335.mp3?filename=kontraa-kathmandu-arabic-trap-music-132034.mp3', 34.3364)
SFX_COUNT = ('https://cdn.pixabay.com/download/audio/2025/04/15/audio_51ab827e36.mp3?filename=arunangshubanerjee-100-bank-notes-counted-on-loose-note-counter-no-errors-327647.mp3', 0.6)
SFX_CLICK = ('https://cdn.pixabay.com/download/audio/2022/03/14/audio_c9af7a08eb.mp3?filename=freesound_community-gas-station-pump-and-nozzle-sounds-70597.mp3', 25.05)

def _get(url, path):
    if os.path.exists(path) and os.path.getsize(path) > 10000: return True
    r = subprocess.run(['curl', '-sS', '-m', '90', '-o', path, '-w', '%{http_code}', url], capture_output=True, text=True)
    return r.stdout.strip() == '200' and os.path.getsize(path) > 10000

def _dec(path, ss=None, t=None, af=None):
    cmd = ['ffmpeg', '-v', 'error']
    if ss is not None: cmd += ['-ss', f'{ss:.4f}']
    if t is not None: cmd += ['-t', f'{t:.3f}']
    cmd += ['-i', path]
    if af: cmd += ['-af', af]
    cmd += ['-ar', str(SR), '-ac', '2', '-f', 'f32le', '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2).copy()

def _rms(x): return float(np.sqrt(np.mean(x ** 2)) + 1e-9)

def build_audio(cfg, lands, tick_frames, nframes, workdir=None):
    """Music cut so its drop falls on the first price, plus the counting machine and the clicks, all on the same grid.
    Returns the path of the finished wav, or None (the reel then stays silent)."""
    workdir = workdir or os.environ.get('REEL_AUDIO_DIR', '/home/claude/price/audio')
    try:
        os.makedirs(workdir, exist_ok=True)
        name, url, drop_src = TRACK
        src = f'{workdir}/{name}.mp3'
        if not _get(url, src): print('audio skipped: music download failed'); return None
        N = int(round(nframes / FPS * SR))
        at = lambda f: int(round((f / FPS + AUDIO_LAG) * SR))
        # --- music: find the drop in the samples themselves and put it exactly on the first price
        pre = 0.05
        s0 = drop_src - (lands[0] / FPS + AUDIO_LAG + pre) * SPEED
        mus = _dec(src, ss=s0, t=(nframes / FPS + pre + 0.3) * SPEED, af='aresample=44100,asetrate=47250')
        k = SR // 1000
        sm = np.convolve(np.abs(mus).mean(axis=1), np.ones(k) / k, 'same')
        exp_i = int(pre * SR) + at(lands[0])
        a, b = max(0, exp_i - int(0.08 * SR)), exp_i + int(0.12 * SR)
        i_drop = a + int(np.argmax(sm[a:b] > 0.25 * sm[a:b].max()))
        if abs(i_drop - exp_i) > int(0.06 * SR): i_drop = exp_i
        start = max(0, i_drop - at(lands[0]))
        mus = mus[start:start + N]
        if len(mus) < N: mus = np.vstack([mus, np.zeros((N - len(mus), 2), np.float32)])
        mus *= 0.25 / _rms(mus[at(lands[0]):])
        fi, fo = int(0.005 * SR), int(0.03 * SR)
        mus[:fi] *= np.linspace(0, 1, fi)[:, None]; mus[-fo:] *= np.linspace(1, 0, fo)[:, None]
        sfx = np.zeros((N, 2), np.float32)
        # --- counting machine: a texture, not a rhythm (its own flutter wanders between 17.5 and 19.5 notes a second, measured),
        #     so it carries the tension by its LEVEL: it swells through the silent beat, ducks under the music at the drop,
        #     steps down every time one more price has landed, and stops dead with the last one
        cu, cs = SFX_COUNT
        if _get(cu, f'{workdir}/counter_src.mp3'):
            cnt = _dec(f'{workdir}/counter_src.mp3', ss=cs, t=4.9, af='highpass=f=150')
            lag, end = at(0), at(lands[-1]) + int(0.02 * SR)
            seg = cnt[:end - lag].copy(); seg *= 0.10 / _rms(seg)
            idx = np.arange(len(seg)) + lag; d0 = at(lands[0])
            lvl = np.where(idx < d0, 0.35 + 0.50 * (idx / d0) ** 2, 0.60)
            for j, L in enumerate(lands[1:-1]):
                lvl = np.where(idx >= at(L), (0.50, 0.42, 0.34)[min(j, 2)], lvl)
            fo2 = int(0.06 * SR); lvl[-fo2:] *= np.linspace(1, 0, fo2)
            sfx[lag:lag + len(seg)] += seg * lvl[:, None]
        # --- pump-nozzle click: a soft one every time a digit locks, a full one when a price lands
        uu, us = SFX_CLICK
        if _get(uu, f'{workdir}/click_src.mp3'):
            cl = _dec(f'{workdir}/click_src.mp3', ss=us, t=0.5)
            m = np.abs(cl).mean(axis=1); att = int(np.argmax(m > 0.25 * m.max()))
            cl = cl[max(0, att - 48): att + int(0.22 * SR)]; cl /= float(np.abs(cl).max())
            cl[-2400:] *= np.linspace(1, 0, 2400)[:, None]
            tick = cl[:int(0.06 * SR)].copy(); tick[-960:] *= np.linspace(1, 0, 960)[:, None]
            def put(f, snd, g):
                i = at(f) - 48
                if 0 <= i < N - len(snd): sfx[i:i + len(snd)] += snd * g
            first = [f for f in tick_frames if f < lands[0]]
            for j, f in enumerate(tick_frames):
                put(f, tick, (0.38, 0.42, 0.50)[min(j, 2)] if f in first else 0.30)     # tik, tik, TIK ... then the drop; later ones ride the music like a hi-hat
            for L in lands: put(L, cl, 0.46)
        mix = mus + sfx
        # --- one fixed gain to -14 LUFS (no automatic levelling: the quiet breath before the drop must stay quiet)
        raw = f'{workdir}/mix_raw.wav'; _wav(raw, mix)
        r = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', raw, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True)
        import re
        mI = re.findall(r'I:\s*(-?\d+\.\d+) LUFS', r.stderr)
        gain = 10 ** ((-14.0 - float(mI[-1])) / 20) if mI else 0.2 / _rms(mix)
        mix = mix * min(gain, 4.0)
        over = np.abs(mix) > 0.70                      # soft ceiling at 0.84, leaving room for what AAC and the platforms add on top
        mix[over] = np.sign(mix[over]) * (0.70 + 0.14 * np.tanh((np.abs(mix[over]) - 0.70) / 0.14))
        outp = f'{workdir}/mix.wav'; _wav(outp, mix)
        cfg['track_used'] = name
        return outp
    except Exception as e:
        print('audio skipped:', e); return None

def _wav(path, x):
    import wave
    w = wave.open(path, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes()); w.close()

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

def _fade(img, k):
    if k >= 1: return img
    a = np.array(img); a[..., 3] = (a[..., 3] * max(0.0, k)).astype(np.uint8); return Image.fromarray(a)

# ---------- moving background: dollar bills and fuel drops drifting down ----------
def _bill_sprite(w=380):
    """A stylised 100-dollar note (not a copy of a real one), drawn at 2x and scaled down for clean edges."""
    S = 2; W2, H2 = w * S, int(w * 0.43) * S
    im = Image.new('RGBA', (W2, H2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, W2 - 1, H2 - 1], 14 * S, fill=(118, 160, 112, 255))
    d.rounded_rectangle([8 * S, 8 * S, W2 - 8 * S, H2 - 8 * S], 10 * S, outline=(56, 96, 60, 255), width=3 * S)
    d.rounded_rectangle([16 * S, 16 * S, W2 - 16 * S, H2 - 16 * S], 8 * S, outline=(160, 196, 150, 255), width=2 * S)
    cx, cy, rx, ry = W2 // 2, H2 // 2, int(W2 * 0.16), int(H2 * 0.36)
    d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(196, 220, 186, 255), outline=(56, 96, 60, 255), width=3 * S)
    f = ImageFont.truetype(FONT, 64 * S, layout_engine=ImageFont.Layout.RAQM)
    d.text((cx, cy), '$', font=f, fill=(46, 84, 52, 255), anchor='mm')
    f2 = ImageFont.truetype(FONT, 34 * S, layout_engine=ImageFont.Layout.RAQM)
    for (x, y, an) in ((26 * S, 22 * S, 'la'), (W2 - 26 * S, H2 - 22 * S, 'rd')):
        d.text((x, y), '100', font=f2, fill=(46, 84, 52, 255), anchor=an)
    return im.resize((W2 // S, H2 // S), Image.LANCZOS)

def _drop_sprite(h=120):
    S = 2; H2 = h * S; W2 = int(h * 0.72) * S
    im = Image.new('RGBA', (W2, H2), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    r = W2 // 2 - 2 * S; cx, cy = W2 // 2, H2 - r - 2 * S
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 190, 30, 255))
    d.polygon([(cx - r * 0.86, cy - r * 0.5), (cx + r * 0.86, cy - r * 0.5), (cx, 2 * S)], fill=(255, 190, 30, 255))
    d.ellipse([cx - r * 0.45, cy - r * 0.35, cx - r * 0.05, cy + r * 0.25], fill=(255, 240, 190, 200))   # shine
    return im.resize((W2 // S, H2 // S), Image.LANCZOS)

class Road:
    """Money and fuel floating down behind the prices. They hang in slow motion during the silent beat,
    surge on the drop, and lurch a little on every drum hit; a soft glow behind the cards breathes with the drums."""
    def __init__(self, nframes, seed=11):
        import random
        rnd = random.Random(seed)
        self.base = background()
        bill, drop = _bill_sprite(), _drop_sprite()
        self.items = []
        for i in range(9):                        # notes
            depth = rnd.uniform(0.45, 1.0)
            spr = bill.resize((int(bill.width * depth), int(bill.height * depth)), Image.BILINEAR)
            if depth < 0.7: spr = spr.filter(ImageFilter.GaussianBlur(2.5))
            self.items.append(dict(spr=spr, x=rnd.uniform(-60, W + 60), y0=rnd.uniform(-300, H), v=90 + 170 * depth,
                                   sway=rnd.uniform(30, 90), fs=rnd.uniform(0.35, 0.7), ph=rnd.uniform(0, 6.28),
                                   rot0=rnd.uniform(-35, 35), rotv=rnd.uniform(-25, 25), a=0.45 + 0.45 * depth))
        for i in range(7):                        # fuel drops
            depth = rnd.uniform(0.4, 0.95)
            spr = drop.resize((int(drop.width * depth), int(drop.height * depth)), Image.BILINEAR)
            if depth < 0.6: spr = spr.filter(ImageFilter.GaussianBlur(2))
            self.items.append(dict(spr=spr, x=rnd.uniform(0, W), y0=rnd.uniform(-200, H), v=200 + 260 * depth,
                                   sway=rnd.uniform(6, 18), fs=rnd.uniform(0.8, 1.4), ph=rnd.uniform(0, 6.28),
                                   rot0=0, rotv=0, a=0.45 + 0.4 * depth))
        self.items.sort(key=lambda it: it['v'])  # far first, near last
        # the background's own clock: 30% speed during the breath, then normal speed plus a push on every hit
        tau = [0.0]
        for f in range(1, nframes + 1):
            sp = (0.30 if f <= fr(0) else 1.0) + 2.6 * drum(f, 3.0)
            tau.append(tau[-1] + sp / FPS)
        self.tau = tau
        q = 4; gw, gh = W // q, H // q
        yy, xx = np.mgrid[0:gh, 0:gw]
        d = np.sqrt(((xx - gw / 2) / (gw * 0.62)) ** 2 + ((yy - 760 / q) / (gh * 0.36)) ** 2)
        self.glow_a = (np.clip(1 - d, 0, 1) ** 1.6 * 120).astype(np.float32)
        self.glow_rgb = np.zeros((gh, gw, 4), np.uint8); self.glow_rgb[..., 0] = 255; self.glow_rgb[..., 1] = 205; self.glow_rgb[..., 2] = 90
    def frame(self, f):
        t = self.tau[min(f, len(self.tau) - 1)]
        im = self.base.copy()
        p = min(1.0, 0.75 * drum(f, 4.0))
        if p > 0.03:
            g = self.glow_rgb.copy(); g[..., 3] = (self.glow_a * p).astype(np.uint8)
            im.alpha_composite(Image.fromarray(g).resize((W, H), Image.BILINEAR))
        for it in self.items:
            span = H + 500
            y = (it['y0'] + it['v'] * t) % span - 250
            x = it['x'] + it['sway'] * math.sin(it['fs'] * t * 2 * math.pi + it['ph'])
            ang = it['rot0'] + it['rotv'] * t + 12 * math.sin(it['fs'] * t * 2 * math.pi + it['ph'])
            spr = it['spr'].rotate(ang, resample=Image.BICUBIC, expand=True) if abs(ang) > 0.5 else it['spr']
            if it['a'] < 1:
                spr = _fade(spr, it['a'])
            im.alpha_composite(spr, (int(x - spr.width / 2), int(y - spr.height / 2)))
        return im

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
        self.strip_blur = self.strip.resize((self.cw, self.ch * 11 // 4), Image.BILINEAR).resize((self.cw, self.ch * 11), Image.BILINEAR)
        cb = f.getbbox(',')
        self.comma = Image.new('RGBA', (cb[2] - cb[0] + 6, self.ch + 40), (0, 0, 0, 0))
        ImageDraw.Draw(self.comma).text((3 - cb[0], -self.top), ',', font=f, fill=color)
    def width(self, s):
        return sum(self.cw if c.isdigit() else self.comma.width for c in s)
    def draw(self, canvas, x0, y0, s, wheels, blur=None, dy=None):
        pad = 16
        lay = Image.new('RGBA', (self.width(s), self.ch + 2 * pad), (0, 0, 0, 0))
        k = 0; x = 0
        for c in s:
            if c.isdigit():
                w = wheels[k] % 10.0
                strip = self.strip_blur if (blur and blur[k]) else self.strip
                yy = int(round(w * self.ch))
                cell = strip.crop((0, yy, self.cw, yy + self.ch))
                if not hasattr(self, 'mask'):
                    v = np.ones(self.ch); e = int(self.ch * 0.2)
                    v[:e] = np.linspace(0, 1, e); v[-e:] = np.linspace(1, 0, e)
                    self.mask = v
                if abs(w - round(w)) > 0.02:                     # still rolling: soften the top and bottom edge
                    a_ = np.array(cell); a_[..., 3] = (a_[..., 3] * self.mask[:, None]).astype(np.uint8); cell = Image.fromarray(a_)
                lay.alpha_composite(cell, (x, pad + (dy[k] if dy else 0)))
                x += self.cw; k += 1
            else:
                x += self.comma.width
        canvas.alpha_composite(lay, (x0, y0 - pad))
        x = x0
        for c in s:
            if c.isdigit(): x += self.cw
            else: canvas.alpha_composite(self.comma, (x, y0)); x += self.comma.width

def wheel_path(a, b, cycles, up):
    if up: return lambda e: a + ((b - a) % 10 + 10 * cycles) * e
    return lambda e: a - ((a - b) % 10 + 10 * cycles) * e

def _scale(img, sc):
    if abs(sc - 1) < 0.004: return img
    return img.resize((max(1, int(img.width * sc)), max(1, int(img.height * sc))), Image.BILINEAR)

def _pop(x):
    """0..1 -> scale with a small overshoot (1.12 then settle at 1)."""
    x = min(max(x, 0.0), 1.0)
    return 0.6 + 0.4 * x + 0.12 * math.sin(math.pi * x) if x < 1 else 1.0

def _slam(d, amp=0.22, tau=1.7):
    """Scale for something that appears on a drum hit: biggest on the hit frame itself, then settles to 1."""
    return 1.0 + amp * math.exp(-d / tau) if d >= 0 else 1.0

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
    items = cfg['items']
    NF = TOTAL_BEATS * BF
    lands = [fr(b) for b in LAND_BEATS[:len(items)]]
    # ---- layout: everything above the platforms' buttons (bottom ~350 px)
    RX0, RX1, RH, RY0, GAP = 60, 960, 140, 505, 14
    PW, M = RX1 - RX0, 26
    odo = Odo(74, YEL)
    SPIN_V, LEAD = 15.0, 3                     # digits per second while spinning; frames already moving at the start
    rows, tick_frames = [], []
    for i, it in enumerate(items):
        new, delta = it['new'], it['delta']; old = new - delta
        sn, so = fmt(new), fmt(old)
        if len(so) != len(sn): so = sn
        panel = rounded((PW, RH), 30, (8, 20, 46, 228), outline=(255, 255, 255, 52))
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
        flash = Image.new('RGBA', (PW + 2 * M, RH + 2 * M), (0, 0, 0, 0))
        ImageDraw.Draw(flash).rounded_rectangle([M - 3, M - 3, M + PW + 2, M + RH + 2], 32, outline=col[:3] + (255,), width=7)
        flash = Image.alpha_composite(flash.filter(ImageFilter.GaussianBlur(7)), flash)
        ll, p2 = text_img('ل.ل', 30, GREY, shadow=False)
        dold = [int(c) for c in so if c.isdigit()]; dnew = [int(c) for c in sn if c.isdigit()]
        n = len(dnew); rup = (delta >= 0)
        # each digit's stopping frame: the three digits before the thousands click in one by one on the 16th notes
        # before the hit (left to right, so the answer narrows), and the last four slam in together on the hit itself
        locks = [lands[i] - 5 * min(3, max(0, (n - 4) - k)) for k in range(n)]
        tick_frames += sorted(set(locks) - {lands[i]})
        plan = []
        for k in range(n):
            base = (dnew[k] - dold[k]) % 10 if rup else (dold[k] - dnew[k]) % 10
            cyc = max(1, int(round((SPIN_V * (locks[k] + LEAD) / FPS - base) / 10)))
            plan.append(base + 10 * cyc)
        rows.append(dict(panel=panel, chip=chip, flash=flash, ll=(ll, p2), s=sn, dold=dold, dnew=dnew, up=rup,
                         locks=locks, plan=plan, y=RY0 + i * (RH + GAP)))
    glow = Image.new('RGBA', (PW + 2 * M, RH + 2 * M), (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([M - 2, M - 2, M + PW + 1, M + RH + 1], 31, outline=YEL, width=5)
    glow = Image.alpha_composite(glow.filter(ImageFilter.GaussianBlur(8)), glow)
    dimmer = rounded((PW, RH), 30, (3, 8, 20, 118))
    road = Road(NF)
    F_P1, F_P2 = fr(PUNCH_BEATS[0]), fr(PUNCH_BEATS[1])
    F_E1, F_E2, F_CTA = fr(END_BEATS[0]), fr(END_BEATS[1]), fr(CTA_BEAT)
    F_LAST = fr(10.5)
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
    punch_a = rounded((pw, ph), 28, YEL); punch_b = rounded((pw, ph), 28, YEL)
    for j, (im, pp) in enumerate(pims):
        pos = ((pw - im.width) // 2, 15 + 62 * j + (62 - im.height) // 2)
        punch_b.alpha_composite(im, pos)
        if j == 0: punch_a.alpha_composite(im, pos)
    q1, q1p = text_img(end1, 60, WHITE, stroke=3)
    q2, q2p = text_img(end2, 42, YEL, stroke=2)
    arr = triangle(40, YEL, False)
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

    def spin(f, lock, dist):
        """Full speed until the very frame it stops on, like a slot-machine reel: no slowing down that gives the answer away early."""
        return dist if f >= lock else dist * (f + LEAD) / (lock + LEAD)

    def hit(d, amp, tau=2.2):
        """Instant jump on the hit frame, then a quick settle."""
        return amp * math.exp(-d / tau) if d >= 0 else 0.0

    def draw_row(im, r, i, f):
        L = lands[i]; prevL = lands[i - 1] if i else 0
        lay = Image.new('RGBA', (PW + 2 * M, RH + 2 * M), (0, 0, 0, 0))
        lay.alpha_composite(r['panel'], (M, M))
        wheels, blur, dy = [], [], []
        for k in range(len(r['dnew'])):
            lk = r['locks'][k]; pos = spin(f, lk, r['plan'][k])
            wheels.append(r['dold'][k] + pos if r['up'] else r['dold'][k] - pos)
            blur.append(f < lk)
            d = f - lk
            dy.append(int(round(-(13 if lk == L else 7) * math.exp(-d / 2.0) * math.cos(d * 1.3))) if 0 <= d < 9 else 0)
        nw = odo.width(r['s']); x0 = M + PW - 240 - nw
        odo.draw(lay, x0, M + (RH - odo.ch) // 2 - 4, r['s'], wheels, blur, dy)
        ll, p2 = r['ll']
        lay.alpha_composite(ll, (x0 - (ll.width - 2 * p2) - 12 - p2, M + RH // 2 + 6 - p2))
        sc = 1.0
        if f >= L:                                   # landed: the arrow pops on the same frame as the drum hit
            d = f - L
            ch = _scale(r['chip'], _slam(d, 0.30))
            cx, cy = M + 28 + r['chip'].width // 2, M + RH // 2
            lay.alpha_composite(ch, (cx - ch.width // 2, cy - ch.height // 2))
            if d < 10: lay.alpha_composite(_fade(r['flash'], 1 - d / 10))
            sc = 1 + hit(d, 0.04)
        elif f >= prevL:                             # next to land: a glow that tightens until the hit
            prog = (f - prevL) / max(1, L - prevL)
            a = 0.30 + 0.70 * prog ** 1.6
            for lk in set(r['locks']) - {L}:
                if 0 <= f - lk < 4: a = min(1.0, a + 0.35 * (1 - (f - lk) / 4))
            lay.alpha_composite(_fade(glow, a))
            sc = 1 + 0.012 * prog
        else:                                        # not its turn yet: kept in the dark so the eye stays on one row
            lay.alpha_composite(dimmer, (M, M))
        if abs(sc - 1) > 0.002:
            lay = lay.resize((int(round(lay.width * sc)), int(round(lay.height * sc))), Image.BILINEAR)
        im.alpha_composite(lay, (RX0 + PW // 2 - lay.width // 2, r['y'] + RH // 2 - lay.height // 2))

    def camera(im, f):
        """A slow push-in during the silent beat, a punch on the drop, and a small nudge on the other big hits."""
        z = 1.0
        if f < lands[0]: z += 0.03 * (f / lands[0]) ** 2
        z += hit(f - lands[0], 0.045, 3.0)
        for fa, amp in [(L, 0.014) for L in lands[1:]] + [(F_P1, 0.02), (F_E1, 0.012)]:
            z += hit(f - fa, amp, 2.5)
        if z - 1 < 0.0015: return im
        big = im.resize((int(round(W * z)), int(round(H * z))), Image.BILINEAR)
        cx, cy = W / 2, 760
        left, top = int(round(cx * z - cx)), int(round(cy * z - cy))
        return big.crop((left, top, left + W, top + H))

    def frame(f):
        im = road.frame(f)
        im.alpha_composite(brand, (W // 2 - brand.width // 2, 150 - bp))
        im.alpha_composite(hook, (W // 2 - hook.width // 2, 238 - hook.height // 2))
        ti = _scale(title, 1.0 + 0.028 * min(1.3, drum(f, 2.5)))                 # the title nods with the drums
        im.alpha_composite(ti, (W // 2 - ti.width // 2, 345 - ti.height // 2))
        if f < lands[-1] + 6:                                                   # the two arrows trade places on every 8th note
            k = 1.0 if f < lands[-1] else 1 - (f - lands[-1]) / 6
            ph_ = (f // (BF // 2)) % 2
            half = (title.width - 2 * tp) // 2 + 70
            im.alpha_composite(_fade(up_t, k * (1.0 if ph_ == 0 else 0.3)), (W // 2 + half - 35, 345 - 35))
            im.alpha_composite(_fade(dn_t, k * (1.0 if ph_ == 1 else 0.3)), (W // 2 - half - 35, 345 - 35))
        im.alpha_composite(datechip, (W // 2 - datechip.width // 2, 430))
        for i, r in enumerate(rows):
            draw_row(im, r, i, f)
        if f >= F_P1:
            two = len(plines) > 1
            pu = punch_b if (f >= F_P2 or not two) else punch_a
            sc = _slam(f - F_P1, 0.14) + (hit(f - F_P2, 0.07) if two else 0.0)
            pu2 = _scale(pu, sc)
            im.alpha_composite(pu2, (W // 2 - pu2.width // 2, PY + ph // 2 - pu2.height // 2))
        if f >= F_E1:
            d = f - F_E1
            a1 = _scale(q1, _slam(d, 0.14) + hit(f - F_LAST, 0.05, 2.5))
            im.alpha_composite(a1, (W // 2 - a1.width // 2, QY + 40 - a1.height // 2))
        if f >= F_E2:
            d = f - F_E2; al = 1.0
            a2 = _scale(q2, _slam(d, 0.14))
            im.alpha_composite(a2, (W // 2 - a2.width // 2, QY + 118 - a2.height // 2))
            bob = int(round(8 * math.sin(2 * math.pi * d / BF)))
            im.alpha_composite(_fade(arr, al), (W // 2 - 20, QY + 160 + bob))
        if f >= F_CTA:
            d = f - F_CTA
            c2 = _scale(cta, _slam(d, 0.08))
            im.alpha_composite(c2, (W // 2 - c2.width // 2, QY + 226 - cp + (cta.height - c2.height) // 2))
        if f < lands[0]:                                                        # holding its breath: the picture darkens a little...
            a = int(70 * (f / lands[0]) ** 1.5)
            if a > 2: im.alpha_composite(Image.new('RGBA', (W, H), (0, 0, 0, a)))
        elif f - lands[0] < 4:                                                  # ...and lights up on the drop
            im.alpha_composite(Image.new('RGBA', (W, H), (255, 255, 255, int(30 * math.exp(-(f - lands[0]) / 1.4)))))
        return camera(im, f).convert('RGB')

    if out.endswith('.png'):
        for tt in cfg.get('stills', [0.0, 0.5, 0.7, 3.4, 7.9]):
            frame(min(NF - 1, int(round(tt * FPS)))).save(out.replace('.png', f'_{tt}.png'))
        return
    vtmp = out + '.video.mp4'
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', vtmp], stdin=subprocess.PIPE)
    for fi in range(NF):
        p.stdin.write(frame(fi).tobytes())
    p.stdin.close(); p.wait()
    DUR = NF / FPS
    wav = build_audio(cfg, lands, tick_frames, NF) if cfg.get('audio') == 'auto' else None
    if wav:
        cmd = ['ffmpeg', '-v', 'error', '-y', '-i', vtmp, '-i', wav, '-map', '0:v', '-map', '1:a',
               '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-t', str(DUR), '-movflags', '+faststart', out]
    else:
        cmd = ['ffmpeg', '-v', 'error', '-y', '-i', vtmp, '-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-map', '0:v', '-map', '1:a',
               '-c:v', 'copy', '-c:a', 'aac', '-b:a', '128k', '-t', str(DUR), '-movflags', '+faststart', out]
    subprocess.run(cmd, check=True)
    os.remove(vtmp)
    fbig, tt = captions(cfg, date_txt)
    open(out.rsplit('.', 1)[0] + ' - caption FB IG.txt', 'w').write(fbig)
    open(out.rsplit('.', 1)[0] + ' - caption TikTok.txt', 'w').write(tt)

if __name__ == '__main__':
    cfg = json.load(open(sys.argv[1])); build(cfg, sys.argv[2])
