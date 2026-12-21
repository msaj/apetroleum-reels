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

def auto_punch(items, month):
    winter = month in (11, 12, 1, 2, 3)
    by = {it['key']: it for it in items}
    if all(it['delta'] == 0 for it in items):
        return 'ولا شي تغيّر… الأسعار متل ما هي'
    order = sorted(items, key=lambda it: (-abs(it['delta']), ['b95', 'diesel', 'gas', 'b98'].index(it['key'])))
    top = order[0]
    if top['key'] == 'b98': top = by['b95'] if by['b95']['delta'] else top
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

def captions(cfg, date_txt):
    lines = []
    for it in cfg['items']:
        d = it['delta']
        ch = f"(+{d:,})" if d > 0 else (f"(−{abs(d):,})" if d < 0 else "(ثابت)")
        lines.append(f"{it['label']}: {it['new']:,} ل.ل {ch}")
    fbig = (f"طلع ولا نزل؟ أسعار المحروقات اليوم، {date_txt} ⛽\n\n" + "\n".join(lines) +
            f"\n\n{cfg['punch']}\nمازوت تدفئة وغاز مع توصيل: {PHONE}\n📍 محطة A.Petroleum · IPT المنية\n\n#أسعار_المحروقات #المنية #لبنان #بنزين")
    tt = (f"طلع ولا نزل؟ أسعار المحروقات اليوم {date_txt} ⛽ " + " | ".join(lines) +
          " #أسعار_المحروقات #لبنان #المنية #بنزين")
    return fbig, tt


# ---------- audio assets (Pixabay, free licence, not Content ID registered) ----------
TRACKS = [  # (name, url, start second so the beat lands with the first price)
    ('car-promo-beat', 'https://cdn.pixabay.com/download/audio/2026/03/20/audio_0d6016ca75.mp3?filename=prettyjohn1-car-car-promo-beat-505646.mp3', 7.484),
    ('funk', 'https://cdn.pixabay.com/download/audio/2026/03/17/audio_e60526735a.mp3?filename=prettyjohn1-funk-503900.mp3', 0.913),
    ('happy-ad-hiphop', 'https://cdn.pixabay.com/download/audio/2026/10/28/audio_4c59673ad6.mp3?filename=bombinsound-happy-advertising-hip-hop-magic-moments-628139.mp3', 0.704),
    ('arabic-fashion', 'https://cdn.pixabay.com/download/audio/2026/06/09/audio_223eba267a.mp3?filename=vibemode-fashion-arabic-fashion-545912.mp3', 48.421),
    ('gym-phonk', 'https://cdn.pixabay.com/download/audio/2026/07/22/audio_1e12c91979.mp3?filename=sub_clair-gym-phonk-571899.mp3', 4.14),
]
SFX_CLICK = ('https://cdn.pixabay.com/download/audio/2022/03/14/audio_c9af7a08eb.mp3?filename=freesound_community-gas-station-pump-and-nozzle-sounds-70597.mp3', 25.08, 0.32)
SFX_ROLL = ('https://cdn.pixabay.com/download/audio/2022/03/15/audio_49d5f196ba.mp3?filename=freesound_community-old-gas-pump-72520.mp3', 2.0, 4.0)

def _get(url, path):
    import os
    if os.path.exists(path) and os.path.getsize(path) > 10000: return True
    r = subprocess.run(['curl', '-sS', '-m', '90', '-o', path, '-w', '%{http_code}', url], capture_output=True, text=True)
    return r.stdout.strip() == '200' and os.path.getsize(path) > 10000

def prepare_audio(cfg, workdir=os.environ.get('REEL_AUDIO_DIR', '/home/claude/price/audio'), dur=9.0):
    """Downloads (once) and cuts the music bed + pump sounds. Returns False if anything fails (reel stays silent)."""
    import os, datetime
    os.makedirs(workdir, exist_ok=True)
    try:
        if 'track' in cfg:
            name, url, st = next(t for t in TRACKS if t[0] == cfg['track'])
        else:
            name, url, st = TRACKS[datetime.date.fromisoformat(cfg['date']).toordinal() % len(TRACKS)]
        src = f'{workdir}/{name}.mp3'
        if not _get(url, src): print('audio skipped: music download failed'); return False
        cu, cs, cd = SFX_CLICK; ru, rs, rd = SFX_ROLL
        if not (_get(cu, f'{workdir}/click_src.mp3') and _get(ru, f'{workdir}/roll_src.mp3')): print('audio skipped: sound download failed'); return False
        run = lambda a: subprocess.run(['ffmpeg', '-v', 'error', '-y'] + a, check=True)
        run(['-ss', str(st), '-t', str(dur + 0.5), '-i', src, '-af', 'loudnorm=I=-17:TP=-2', '-ar', '48000', '-ac', '2', f'{workdir}/music_seg.wav'])
        run(['-ss', str(cs), '-t', str(cd), '-i', f'{workdir}/click_src.mp3', '-af', 'afade=t=out:st=0.2:d=0.12,loudnorm=I=-14:TP=-2', '-ar', '48000', '-ac', '2', f'{workdir}/click.wav'])
        run(['-ss', str(rs), '-t', str(rd), '-i', f'{workdir}/roll_src.mp3', '-af', 'highpass=f=120,loudnorm=I=-20:TP=-3', '-ar', '48000', '-ac', '2', f'{workdir}/roll.wav'])
        cfg['music'] = f'{workdir}/music_seg.wav'; cfg['music_start'] = 0
        cfg['sfx_land'] = f'{workdir}/click.wav'; cfg['sfx_roll'] = f'{workdir}/roll.wav'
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

def build(cfg, out):
    date_txt, month = date_ar(cfg['date'])
    cfg.setdefault('punch', auto_punch(cfg['items'], month))
    cfg.setdefault('cta', 'مازوت تدفئة وغاز مع توصيل:')
    cfg.setdefault('cta_num', PHONE)
    bg = background()
    items = cfg['items']
    rows = []
    RX0, RX1, RH, RY0, GAP = 60, 960, 168, 560, 26
    odo = Odo(76, YEL)
    for i, it in enumerate(items):
        new, delta = it['new'], it['delta']; old = new - delta
        sn, so = fmt(new), fmt(old)
        if len(so) != len(sn): so = sn  # safety: same digit count only
        panel = rounded((RX1 - RX0, RH), 34, (255, 255, 255, 22), outline=(255, 255, 255, 40))
        lab, p = text_img(it['label'], 54, WHITE, stroke=2)
        panel.alpha_composite(lab, (panel.width - lab.width + p - 34, 22 - p + 4))
        sub, p = text_img(it['sub'], 32, GREY, shadow=False)
        panel.alpha_composite(sub, (panel.width - sub.width + p - 36, 102 - p))
        # chip
        if delta > 0: col, up = RED, True
        elif delta < 0: col, up = GREEN, False
        else: col, up = NEUT, None
        ctext = fmt(abs(delta)) if delta else 'ثابت'
        ct, p = text_img(ctext, 36, WHITE, shadow=False, direction=('ltr' if delta else 'rtl'))
        cwid = ct.width - 2 * p + (66 if delta else 40)
        chip = rounded((cwid, 64), 32, col)
        cd = ImageDraw.Draw(chip)
        if delta:
            cx, cy = 30, 32
            tri = [(cx - 13, cy + 8), (cx + 13, cy + 8), (cx, cy - 12)] if up else [(cx - 13, cy - 8), (cx + 13, cy - 8), (cx, cy + 12)]
            cd.polygon(tri, fill=WHITE)
            chip.alpha_composite(ct, (50 - p, 32 - ct.height // 2))
        else:
            chip.alpha_composite(ct, ((cwid - ct.width) // 2, 32 - ct.height // 2))
        ll, p2 = text_img('ل.ل', 30, GREY, shadow=False)
        digits_old = [int(c) for c in so if c.isdigit()]; digits_new = [int(c) for c in sn if c.isdigit()]
        rows.append(dict(panel=panel, chip=chip, ll=(ll, p2), s=sn, dold=digits_old, dnew=digits_new,
                         up=(delta >= 0), y=RY0 + i * (RH + GAP)))
    # timings: one row at a time (appear, roll, land, arrow), then the next row
    n0 = len(rows[0]['dnew'])
    starts, lands, chips = [], [], []
    t0 = 0.35
    for i in range(len(rows)):
        starts.append(t0)
        lands.append(t0 + 0.15 + 1.0 + 0.07 * (n0 - 1) if i == 0 else t0 + 0.9)
        chips.append(lands[-1] + 0.03)
        t0 = chips[-1] + 0.3
    T_PUNCH = chips[-1] + 0.4; T_CTA = T_PUNCH + 0.5
    title, tp = text_img(cfg.get('title', 'طلع ولا نزل؟'), 112, WHITE, stroke=3)
    dt, dp = text_img(date_txt, 52, NAVY, shadow=False)
    sub = rounded((dt.width - 2 * dp + 70, 84), 42, YEL)
    sub.alpha_composite(dt, ((sub.width - dt.width) // 2, (84 - dt.height) // 2))
    sp = 0
    punch_txt = cfg['punch']; cta_txt = cfg['cta']
    pt, pp = text_img(punch_txt, 50, NAVY, shadow=False)
    punch = rounded((min(pt.width - 2 * pp + 80, 980), 104), 30, YEL)
    punch.alpha_composite(pt, ((punch.width - pt.width) // 2, (punch.height - pt.height) // 2))
    cta, cp = text_img(cta_txt, 40, WHITE, stroke=2)
    if cfg.get('cta_num'):
        num, npd = text_img(cfg['cta_num'], 40, YEL, stroke=2, direction='ltr')
        wa, wn = cta.width - 2 * cp, num.width - 2 * npd
        comb = Image.new('RGBA', (wa + wn + 18 + 2 * cp, max(cta.height, num.height)), (0, 0, 0, 0))
        comb.alpha_composite(num, (cp - npd, (comb.height - num.height) // 2))
        comb.alpha_composite(cta, (cp + wn + 18 - cp, (comb.height - cta.height) // 2))
        cta = comb
    brand, bp = text_img(cfg.get('brand', 'A.Petroleum'), 38, GREY, stroke=1, direction='ltr')
    PY = RY0 + 4 * (RH + GAP) + 6
    DUR = cfg.get('duration', round(max(9.0, T_CTA + 3.0)))

    def frame(t):
        im = bg.copy()
        # title pop
        e = ease(t / 0.3); sc = 0.88 + 0.12 * e
        ti = title.resize((int(title.width * sc), int(title.height * sc)), Image.BILINEAR) if sc < 0.999 else title
        if e > 0:
            if e < 1:
                a = np.array(ti); a[..., 3] = (a[..., 3] * e).astype(np.uint8); ti = Image.fromarray(a)
            im.alpha_composite(ti, (W // 2 - ti.width // 2, 300 - ti.height // 2))
        es = ease((t - 0.15) / 0.3)
        if es > 0:
            s2 = sub
            if es < 1:
                a = np.array(sub); a[..., 3] = (a[..., 3] * es).astype(np.uint8); s2 = Image.fromarray(a)
            im.alpha_composite(s2, (W // 2 - sub.width // 2, 395))
        for i, r in enumerate(rows):
            st = starts[i]; e = ease((t - st) / 0.28)
            if e <= 0: continue
            dx = int((1 - e) * 80)
            pan = r['panel']
            if e < 1:
                a = np.array(pan); a[..., 3] = (a[..., 3] * e).astype(np.uint8); pan = Image.fromarray(a)
            im.alpha_composite(pan, (RX0 + dx, r['y']))
            # digits
            n = len(r['dnew'])
            wheels = []
            for k in range(n):
                a0, b0 = r['dold'][k], r['dnew'][k]
                if i == 0:
                    dur = 1.0 + 0.07 * k; cyc = 2
                    pth = wheel_path(a0, b0, cyc, r['up'])
                    wheels.append(pth(ease((t - st - 0.15) / dur)))
                else:
                    if a0 == b0: wheels.append(a0); continue
                    pth = wheel_path(a0, b0, 0, r['up'])
                    wheels.append(pth(ease((t - st - 0.2) / 0.7)))
            nw = odo.width(r['s'])
            x0 = RX1 + dx - 245 - nw
            odo.draw(im, x0, r['y'] + (RH - odo.ch) // 2 - 4, r['s'], wheels)
            ll, p2 = r['ll']
            im.alpha_composite(ll, (x0 - (ll.width - 2 * p2) - 12 - p2, r['y'] + RH // 2 + 6 - p2))
            # chip after roll
            ce = ease((t - chips[i]) / 0.22)
            if ce > 0:
                ch = r['chip']
                if ce < 1:
                    a = np.array(ch); a[..., 3] = (a[..., 3] * ce).astype(np.uint8); ch = Image.fromarray(a)
                im.alpha_composite(ch, (RX0 + 28 + dx, r['y'] + (RH - 64) // 2 - int((1 - ce) * 14)))
        pe = ease((t - T_PUNCH) / 0.35)
        if pe > 0:
            pu = punch
            if pe < 1:
                a = np.array(pu); a[..., 3] = (a[..., 3] * pe).astype(np.uint8); pu = Image.fromarray(a)
            im.alpha_composite(pu, (W // 2 - punch.width // 2 - 30, PY + int((1 - pe) * 40)))
        ce = ease((t - T_CTA) / 0.35)
        if ce > 0:
            c2 = cta
            if ce < 1:
                a = np.array(cta); a[..., 3] = (a[..., 3] * ce).astype(np.uint8); c2 = Image.fromarray(a)
            im.alpha_composite(c2, (W // 2 - cta.width // 2 - 30, PY + 120 - cp + 4))
        be = ease((t - 0.3) / 0.4)
        if be > 0:
            im.alpha_composite(brand, (W // 2 - brand.width // 2, 190 - bp))
        return im.convert('RGB')

    if out.endswith('.png'):
        for tt in cfg.get('stills', [1.0, 3.5, 6.0]):
            frame(tt).save(out.replace('.png', f'_{tt}.png'))
        return
    vtmp = out + '.video.mp4'
    p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p', vtmp], stdin=subprocess.PIPE)
    for fi in range(int(DUR * FPS)):
        p.stdin.write(frame(fi / FPS).tobytes())
    p.stdin.close(); p.wait()
    rolls = [(starts[0] + 0.15, lands[0] - starts[0] - 0.15)] + [(starts[i] + 0.2, 0.7) for i in range(1, len(rows))]
    if cfg.get('audio') == 'auto' and not cfg.get('music'):
        prepare_audio(cfg, dur=DUR)
    inputs, parts = [], []
    if cfg.get('music'):
        inputs += ['-stream_loop', '-1', '-ss', str(cfg.get('music_start', 0)), '-i', cfg['music']]
        mv = cfg.get('music_vol', 0.8)
        parts.append(f"[0:a]atrim=0:{DUR},asetpts=PTS-STARTPTS,afade=t=in:d=0.15,afade=t=out:st={DUR-0.9}:d=0.9,volume={mv}[m]")
    if cfg.get('sfx_land'):
        base = 1 if cfg.get('music') else 0
        for j, tl in enumerate(lands):
            inputs += ['-i', cfg['sfx_land']]
            parts.append(f"[{base + j}:a]adelay={int(tl*1000)}|{int(tl*1000)},volume={cfg.get('click_vol', 0.8)}[s{j}]")
    if cfg.get('sfx_roll'):
        base = (1 if cfg.get('music') else 0) + (len(lands) if cfg.get('sfx_land') else 0)
        for j, (rs_, rd_) in enumerate(rolls):
            inputs += ['-i', cfg['sfx_roll']]
            parts.append(f"[{base + j}:a]atrim=0:{rd_:.2f},asetpts=PTS-STARTPTS,afade=t=in:d=0.06,afade=t=out:st={max(0.0, rd_ - 0.15):.2f}:d=0.15,adelay={int(rs_*1000)}|{int(rs_*1000)},volume={cfg.get('roll_vol', 0.7)}[r{j}]")
    if parts:
        labels = (['[m]'] if cfg.get('music') else []) + ([f'[s{j}]' for j in range(len(lands))] if cfg.get('sfx_land') else []) + ([f'[r{j}]' for j in range(len(rolls))] if cfg.get('sfx_roll') else [])
        fc = ';'.join(parts) + ';' + ''.join(labels) + f"amix=inputs={len(labels)}:normalize=0:duration=longest,atrim=0:{DUR},aformat=sample_rates=48000:channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11[a]"
        import re as _re  # shift audio input indices by 1 (video is input 0)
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
