"""A.Petroleum price reel: check for a new IPT price table, make the reel, publish it to Facebook + Instagram.

Usage (from the repo root):
  python3 reel/run.py check   -> writes new=true/false to $GITHUB_OUTPUT and the table to $RUNNER_TEMP/table.json
  python3 reel/run.py make    -> makes the reel, publishes it (unless DRY_RUN), opens a GitHub issue, updates state/last.json

Environment:
  META_PAGE_TOKEN  Facebook Page access token (GitHub secret). Without it nothing is published.
  DRY_RUN          "true" = make the reel and report it, publish nothing.
  FORCE            "true" = treat the current table as new (for tests; uses the table before it for the changes).
  TEST_TABLE       JSON of a table, used instead of the website (local tests only).
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, 'state', 'last.json')
TMP = os.environ.get('RUNNER_TEMP', '/tmp')
TABLE_FILE = os.path.join(TMP, 'table.json')
API = 'https://apetroleumlb.com/api/fuel'
IPT = 'https://www.iptgroup.com.lb/ipt/en/home'
GRAPH_VER = os.environ.get('GRAPH_VERSION', 'v27.0')
GRAPH = f'https://graph.facebook.com/{GRAPH_VER}'
KEYS = ['p95', 'p98', 'diesel', 'gas']
LABELS = {'p95': ('b95', 'بنزين 95', 'الصفيحة'), 'p98': ('b98', 'بنزين 98', 'الصفيحة'),
          'diesel': ('diesel', 'مازوت', 'الصفيحة'), 'gas': ('gas', 'غاز', 'القارورة')}
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}


def beirut_today():
    return datetime.datetime.now(ZoneInfo('Asia/Beirut')).date()


def env_true(name):
    return os.environ.get(name, '').strip().lower() in ('1', 'true', 'yes')


def http(url, data=None, headers=None, method=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers={**UA, **(headers or {})}, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


# ---------------------------------------------------------------- reading the table
def read_api():
    raw = http(f'{API}?t={int(time.time())}', headers={'Cache-Control': 'no-cache'})
    j = json.loads(raw)
    return {'date': j.get('tableDate'), **{k: j.get(k) for k in KEYS}}


def read_ipt():
    html = http(IPT).decode('utf-8', 'replace')
    names = {'p95': 'UNL 95', 'p98': 'UNL 98', 'diesel': 'Diesel', 'gas': 'Gas (LPG)'}
    out = {}
    for k, label in names.items():
        m = re.search(r'<span class="item-info">' + re.escape(label) + r'</span>\s*<span class="item-price">(.*?)\s*L\.L\.</span>', html, re.I)
        out[k] = int(re.sub(r'[^\d]', '', m.group(1))) if m else None
    d = re.search(r'class="last-update-date"[^>]*>\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*<', html)
    out['date'] = f'{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}' if d else None
    return out


def read_table():
    """Returns (table, notes). Reads IPT directly and the website's copy; both must agree when both answer."""
    if os.environ.get('TEST_TABLE'):
        return json.loads(os.environ['TEST_TABLE']), ['test table']
    notes, ipt, api = [], None, None
    try:
        ipt = read_ipt()
        if any(ipt[k] is None for k in KEYS) or not ipt['date']:
            notes.append('IPT page could not be read fully'); ipt = None
    except Exception as e:
        notes.append(f'IPT page failed: {e}')
    try:
        api = read_api()
        if any(api[k] is None for k in KEYS) or not api['date']:
            notes.append('website API incomplete'); api = None
    except Exception as e:
        notes.append(f'website API failed: {e}')
    if ipt and api and ipt['date'] == api['date']:
        diff = [k for k in KEYS if ipt[k] != api[k]]
        if diff:
            raise SystemExit(f'IPT and the website disagree on {diff}: IPT {ipt} / site {api}')
    table = ipt or api
    if not table:
        raise SystemExit('could not read the price table: ' + '; '.join(notes))
    notes.append('checked: ' + ' + '.join(x for x, t in (('IPT', ipt), ('apetroleumlb.com', api)) if t))
    return table, notes


def load_state():
    with open(STATE, encoding='utf-8') as f:
        return json.load(f)


def save_state(st):
    with open(STATE, 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False, indent=2)
        f.write('\n')


def set_output(**kw):
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a') as f:
            for k, v in kw.items():
                f.write(f'{k}={v}\n')
    print(kw)


# ---------------------------------------------------------------- check
def cmd_check():
    st = load_state()
    table, notes = read_table()
    today = beirut_today()
    last = st['table']
    is_new = table['date'] > last['date'] and any(table[k] != last[k] for k in KEYS)
    if table['date'] > last['date'] and not is_new:
        print('table date moved but prices are the same; recording it silently')
        st['table'] = {**last, 'date': table['date']}
        save_state(st); git_commit_state(f'same prices, table {table["date"]}')
    if env_true('FORCE'):
        is_new = True
    age = (today - datetime.date.fromisoformat(table['date'])).days
    if is_new and not env_true('FORCE') and age > 2:
        print(f'table {table["date"]} is {age} days old: record it, do not post')
        st['prev_table'], st['table'] = st['table'], table
        save_state(st); git_commit_state(f'old table {table["date"]} recorded')
        is_new = False
    if is_new and st.get('blocked') == table['date'] and not env_true('FORCE'):
        print('this table was already stopped by a check; waiting for a person'); is_new = False
    with open(TABLE_FILE, 'w') as f:
        json.dump({'table': table, 'notes': notes}, f, ensure_ascii=False)
    set_output(new=str(is_new).lower(), table_date=table['date'])


# ---------------------------------------------------------------- safety checks
def sanity(table, base):
    problems = []
    for k in KEYS:
        v, b = table[k], base[k]
        if not isinstance(v, int) or not (300_000 < v < 20_000_000):
            problems.append(f'{k}: odd price {v}')
            continue
        d = v - b
        if d % 1000:
            problems.append(f'{k}: change {d} is not whole thousands')
        if abs(d) > 0.15 * b:
            problems.append(f'{k}: change {d} is more than 15%')
    gap = table['p98'] - table['p95']
    if not (0 <= gap <= 80_000):
        problems.append(f'98 minus 95 is {gap}')
    return problems


# ---------------------------------------------------------------- Meta Graph API
def graph(method, path_or_url, token, fields=None, body=None, raw=None, extra_headers=None, timeout=300):
    url = path_or_url if path_or_url.startswith('http') else f'{GRAPH}/{path_or_url}'
    if fields:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(fields)
    headers = {'Authorization': f'Bearer {token}'}
    data = None
    if body is not None:
        data = urllib.parse.urlencode(body).encode()
        headers['Content-Type'] = 'application/x-www-form-urlencoded'
    if raw is not None:
        data = raw
    headers.update(extra_headers or {})
    try:
        return json.loads(http(url, data=data, headers=headers, method=method, timeout=timeout))
    except urllib.error.HTTPError as e:
        short = path_or_url.split('?')[0].replace(token, '***')
        raise RuntimeError(f'{method} {short} -> {e.code} {e.read()[:400].decode("utf-8", "replace")}')


def post_facebook(token, page_id, video, caption):
    start = graph('POST', f'{page_id}/video_reels', token, body={'upload_phase': 'start'})
    vid, up = start['video_id'], start['upload_url']
    size = os.path.getsize(video)
    with open(video, 'rb') as f:
        graph('POST', up, token, raw=f.read(), extra_headers={'Authorization': f'OAuth {token}', 'offset': '0', 'file_size': str(size)})
    graph('POST', f'{page_id}/video_reels', token, body={'upload_phase': 'finish', 'video_id': vid, 'video_state': 'PUBLISHED', 'description': caption})
    link = None
    for _ in range(36):
        time.sleep(10)
        info = graph('GET', vid, token, fields={'fields': 'status,permalink_url'})
        status = (info.get('status') or {})
        if status.get('video_status') == 'error':
            raise RuntimeError(f'Facebook processing error: {status}')
        link = info.get('permalink_url') or link
        if status.get('video_status') == 'ready' and (status.get('publishing_phase') or {}).get('status') in (None, 'complete'):
            break
    return ('https://www.facebook.com' + link) if link and link.startswith('/') else (link or f'video {vid}')


def post_instagram(token, ig_id, video, caption):
    c = graph('POST', f'{ig_id}/media', token, body={'media_type': 'REELS', 'upload_type': 'resumable', 'caption': caption, 'share_to_feed': 'true'})
    cid, uri = c['id'], c['uri']
    size = os.path.getsize(video)
    with open(video, 'rb') as f:
        graph('POST', uri, token, raw=f.read(), extra_headers={'Authorization': f'OAuth {token}', 'offset': '0', 'file_size': str(size)})
    for _ in range(40):
        time.sleep(10)
        s = graph('GET', cid, token, fields={'fields': 'status_code,status'})
        if s.get('status_code') == 'FINISHED':
            break
        if s.get('status_code') in ('ERROR', 'EXPIRED'):
            raise RuntimeError(f'Instagram processing error: {s}')
    else:
        raise RuntimeError('Instagram did not finish processing in time')
    pub = graph('POST', f'{ig_id}/media_publish', token, body={'creation_id': cid})
    return graph('GET', pub['id'], token, fields={'fields': 'permalink'}).get('permalink', f'media {pub["id"]}')



def resolve_page(token):
    """Accepts a Page token, a (long-lived) user token or a system-user token. Returns (page_id, page_token, ig_id)."""
    try:
        acc = graph('GET', 'me/accounts', token, fields={'fields': 'id,name,access_token,instagram_business_account'}).get('data', [])
    except Exception:
        acc = []
    if acc:
        page = next((a for a in acc if 'petroleum' in a.get('name', '').lower()), acc[0])
        return page['id'], page['access_token'], (page.get('instagram_business_account') or {}).get('id')
    me = graph('GET', 'me', token, fields={'fields': 'id,name,instagram_business_account'})
    return me['id'], token, (me.get('instagram_business_account') or {}).get('id')

# ---------------------------------------------------------------- GitHub helpers
def gh(*args, check=True):
    return subprocess.run(['gh', *args], check=check, capture_output=True, text=True)


def issue(title, body, wa=None):
    """Writes a note in the repo and sends Mohamad the same news on WhatsApp."""
    whatsapp(wa or f'{title}\n{os.environ.get("GITHUB_SERVER_URL", "")}/{os.environ.get("GITHUB_REPOSITORY", "")}/issues')
    if not os.environ.get('GITHUB_ACTIONS'):
        print('ISSUE:', title, '\n', body); return
    gh('issue', 'create', '--title', title, '--body', body, check=False)


def wa_phone():
    d = ''.join(c for c in os.environ.get('WA_PHONE', '') if c.isdigit())
    if len(d) == 8:  # local Lebanese number, e.g. 70122266
        d = '961' + d.lstrip('0')
    elif len(d) == 9 and d.startswith('0'):  # e.g. 03562534
        d = '961' + d[1:]
    return '+' + d if d else ''


def whatsapp(text):
    """Sends a WhatsApp message to Mohamad through CallMeBot (secrets WA_PHONE and WA_KEY). Never fails the run."""
    phone, key = wa_phone(), os.environ.get('WA_KEY', '').strip()
    if not (phone and key):
        print('whatsapp: not set up (WA_PHONE / WA_KEY missing)'); return False
    text = text[:1400]
    url = 'https://api.callmebot.com/whatsapp.php?' + urllib.parse.urlencode({'phone': phone, 'text': text, 'apikey': key})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                body = r.read().decode('utf-8', 'replace')
            low = body.lower()[:400]
            ok = r.status == 200 and 'error' not in low and 'invalid' not in low
            print('whatsapp:', 'sent' if ok else 'answer: ' + re.sub(r'<[^>]+>', ' ', body)[:200].replace(key, '***'))
            if ok:
                return True
        except Exception as e:
            print('whatsapp: failed', type(e).__name__, str(e).replace(key, '***')[:150])
        time.sleep(8)
    return False


def git_commit_state(msg):
    if not os.environ.get('GITHUB_ACTIONS'):
        return
    run = lambda *a: subprocess.run(['git', *a], cwd=ROOT, check=False)
    run('config', 'user.name', 'price-reel-bot'); run('config', 'user.email', 'price-reel-bot@users.noreply.github.com')
    run('add', 'state/last.json'); run('commit', '-m', msg); run('push')


# ---------------------------------------------------------------- make
def cmd_make():
    sys.path.insert(0, os.path.join(ROOT, 'reel'))
    import price_reel
    st = load_state()
    with open(TABLE_FILE) as f:
        t = json.load(f)
    table, notes = t['table'], t['notes']
    force = env_true('FORCE')
    base = st['prev_table'] if (force and table['date'] == st['table']['date']) else st['table']
    date_txt, _ = price_reel.date_ar(table['date'])
    run_url = f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"

    problems = sanity(table, base)
    if problems:
        st['blocked'] = table['date']
        save_state(st); git_commit_state(f'stopped table {table["date"]}')
        issue(f'⚠️ ما نشرت ريل أسعار {date_txt}: في أرقام مش راكبة',
              'الفحص وقّف النشر. الأرقام اللي انقرت:\n\n' + json.dumps(table, ensure_ascii=False) +
              '\n\nالجدول اللي قبله:\n\n' + json.dumps(base, ensure_ascii=False) + '\n\nالمشاكل:\n- ' + '\n- '.join(problems) +
              f'\n\nإذا الأرقام صح، شغّل البرنامج يدوياً مع force.\n{run_url}')
        print('stopped:', problems); return

    items = [{'key': LABELS[k][0], 'label': LABELS[k][1], 'sub': LABELS[k][2], 'new': table[k], 'delta': table[k] - base[k]} for k in KEYS]
    cfg = {'date': table['date'], 'items': items, 'audio': 'auto'}
    out = os.path.join(TMP, f'Asaar {table["date"]}.mp4')
    price_reel.build(cfg, out)
    if not cfg.get('track_used'):
        notes.append('music download failed: the reel is silent')
    caption_fb = open(out[:-4] + ' - caption FB IG.txt', encoding='utf-8').read()
    caption_tt = open(out[:-4] + ' - caption TikTok.txt', encoding='utf-8').read()

    token = os.environ.get('META_PAGE_TOKEN', '').strip()
    dry = env_true('DRY_RUN') or not token
    links, errors = {}, []
    if not dry:
        try:
            page_id, token, ig = resolve_page(token)
        except Exception as e:
            errors.append(f'token check: {e}'); page_id = ig = None
        if page_id:
            try:
                links['Facebook'] = post_facebook(token, page_id, out, caption_fb)
            except Exception as e:
                errors.append(f'Facebook: {e}')
            if ig:
                try:
                    links['Instagram'] = post_instagram(token, ig, out, caption_fb)
                except Exception as e:
                    errors.append(f'Instagram: {e}')
            else:
                errors.append('Instagram: no Instagram account linked to this Page token')

    tag = f'asaar-{table["date"]}' + ('-test' if dry else '')
    asset = os.path.join(TMP, f'asaar-{table["date"]}.mp4')
    shutil.copyfile(out, asset)
    if os.environ.get('GITHUB_ACTIONS'):
        gh('release', 'delete', tag, '--yes', '--cleanup-tag', check=False)
        gh('release', 'create', tag, asset, '--title', f'ريل أسعار {date_txt}', '--notes', caption_tt, check=False)
    repo_url = f"{os.environ.get('GITHUB_SERVER_URL', '')}/{os.environ.get('GITHUB_REPOSITORY', '')}"
    rel = f"{repo_url}/releases/tag/{tag}"
    video_link = f"{repo_url}/releases/download/{tag}/asaar-{table['date']}.mp4"

    publish_failed = (not dry) and errors and not links
    first_failure = publish_failed and st.get('failed') != table['date']
    if publish_failed:
        # Nothing went out: keep the old table so the next run tries again, and tell Mohamad only once.
        st['failed'] = table['date']
        save_state(st); git_commit_state(f'publish failed {table["date"]}')
    elif not env_true('DRY_RUN'):  # a manual test changes nothing; a run without the Meta key still records the table
        st['prev_table'], st['table'] = (st['prev_table'], st['table']) if (force and table['date'] == st['table']['date']) else (st['table'], table)
        st.pop('blocked', None); st.pop('failed', None)
        if not dry:
            st.setdefault('posted', {})[table['date']] = {k: v for k, v in links.items()}
        save_state(st)
        git_commit_state(f'price reel {table["date"]}' + (' (draft)' if dry else ''))

    if dry:
        why = 'تجربة بلا نشر' if env_true('DRY_RUN') else 'مفتاح ميتا بعدو مش محطوط'
        title = f'🎬 ريل أسعار {date_txt} جاهز (ما انتشر: {why})'
    elif errors and not links:
        title = f'⚠️ ريل أسعار {date_txt}: النشر ما زبط'
    elif errors:
        title = f'⚠️ ريل أسعار {date_txt}: انتشر بس مش عالكل'
    else:
        title = f'✅ ريل أسعار {date_txt} انتشر على فيسبوك وإنستغرام'
    lines = [f'- {it["label"]}: {it["new"]:,} ل.ل ({"+" if it["delta"] > 0 else ""}{it["delta"]:,})' if it['delta'] else f'- {it["label"]}: {it["new"]:,} ل.ل (ثابت)' for it in items]
    body = '\n'.join([
        '**الأسعار:**', *lines, '',
        *(f'- {k}: {v}' for k, v in links.items()),
        *(['', '**مشاكل:**', *(f'- {e}' for e in errors)] if errors else []),
        '', f'**تيك توك:** نزّل الفيديو من هون وانشره بالتطبيق: {video_link}',
        '', '**كابشن تيك توك:**', '', caption_tt,
        '', f'الموسيقى: {cfg.get("track_used", "بلا موسيقى")}. {"; ".join(notes)}',
        f'\nتفاصيل التشغيل: {run_url}',
    ])
    wa = '\n'.join([
        title, '', *(l[2:] for l in lines), '',
        *(f'{k}: {v}' for k, v in links.items()),
        *(['', 'مشاكل: ' + ' | '.join(e[:120] for e in errors)] if errors else []),
        '', 'لتيك توك، نزّل الفيديو من هون:', video_link,
        '', 'كابشن تيك توك:', caption_tt,
    ])
    if publish_failed and not first_failure:
        print('publish failed again, already reported:', errors); return
    issue(title, body, wa=wa)
    print(title); print(body)


def cmd_checkkey():
    """Checks the Meta key without publishing anything, and reports what it can reach."""
    token = os.environ.get('META_PAGE_TOKEN', '').strip()
    if not token:
        issue('🔑 مفتاح ميتا مش محطوط', 'ما لقيت Secret اسمه META_PAGE_TOKEN بالمخزن.'); return
    try:
        page_id, ptoken, ig = resolve_page(token)
        page = graph('GET', page_id, ptoken, fields={'fields': 'name'})
        igname = graph('GET', ig, ptoken, fields={'fields': 'username'}).get('username') if ig else None
    except Exception as e:
        issue('🔑 مفتاح ميتا ما اشتغل', f'الغلط: {e}'); return
    lines = [f'- صفحة فيسبوك: {page.get("name")}', f'- إنستغرام: {igname or "مش مربوط بهالمفتاح"}']
    ok = bool(igname)
    try:
        info = graph('GET', 'debug_token', token, fields={'input_token': token}).get('data', {})
        exp = info.get('expires_at')
        if exp == 0 or exp is None:
            lines.append('- المفتاح: ما بيخلص ✅')
        else:
            when = datetime.datetime.fromtimestamp(exp, ZoneInfo('Asia/Beirut')).strftime('%Y-%m-%d %H:%M')
            lines.append(f'- ⚠️ المفتاح بيخلص بـ {when} (بيروت). لازم مفتاح ما بيخلص.')
            ok = False
    except Exception as e:
        lines.append(f'- ما قدرت إعرف إيمتى بيخلص المفتاح ({str(e)[:80]})')
    issue(('✅' if ok else '⚠️') + ' فحص مفتاح ميتا (ما انتشر شي)', '\n'.join(lines),
          wa='\n'.join([('✅' if ok else '⚠️') + ' تجربة من برنامج ريل الأسعار (ما انتشر شي)', *(l[2:] for l in lines), '',
                         'هيك رح توصلك رسالة كل ما يطلع جدول أسعار جديد وينزل الريل.']))
    print('\n'.join(lines))


if __name__ == '__main__':
    {'check': cmd_check, 'make': cmd_make, 'checkkey': cmd_checkkey}[sys.argv[1]]()
