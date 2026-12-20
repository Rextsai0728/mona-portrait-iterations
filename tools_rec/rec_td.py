# TD 端錄影：開歷史 toe（已注入 bootstrap）→ 引擎改讀測試影片 → 等 AI 就緒 → 每 REC_MS 存一張 /project1/OUT
import json, os, time, traceback
OUT = os.environ['T_OUT'].rstrip('/') + '/'
VIDEO = os.environ.get('T_VIDEO', 'C:/td_envs/flp_tmp/test_me_rt.mp4')
N = int(os.environ.get('REC_N', '120')); MS = int(os.environ.get('REC_MS', '100'))
OUTOP = os.environ.get('REC_OP', '/project1/OUT')
R = {'stage': 'start', 'log': [], 'n': 0}; S = {}
def dump(): open(OUT + 'result.json', 'w', encoding='utf-8').write(json.dumps(R, ensure_ascii=False, indent=1, default=str))
def log(*a): R['log'].append('%.1f %s' % (time.time() - S.get('t0', time.time()), ' '.join(str(x) for x in a))); dump()
def later(f, ms, *a): run('args[0](*args[1:])', f, *a, delayMilliSeconds=ms)
def safe(f):
    def w(*a):
        try: f(*a)
        except Exception: R['exc'] = traceback.format_exc(); fin()
    return w
def ch(path, n):
    o = op(path)
    try:
        c = o[n] if o is not None else None
        return None if c is None else float(c.eval())
    except Exception: return None
@safe
def go():
    S['t0'] = time.time()
    e = op('/project1/engine')
    log('engine', e)
    if e is not None:
        try: e.par.Camsource = 'video'
        except Exception as x: log('camsource fail', x)
        try: e.par.Videofile = VIDEO
        except Exception as x: log('videofile fail', x)
    w = op('/project1/window')
    if w is not None:
        try: w.par.winopen.pulse()
        except Exception: pass
    later(start_engine, 2500)
@safe
def start_engine():
    e = op('/project1/engine')
    if e is not None and e.op('core') is not None:
        try: e.op('core').module.stop(force=True)
        except Exception: pass
        e.op('core').module.start(); log('engine start')
    later(wait_ready, 1000, 0)
@safe
def wait_ready(n):
    if ch('/project1/osc_raw', 'eng_state') == 3 and ch('/project1/osc_raw', 'r_face') == 1:
        log('ready', n); later(sample, int(os.environ.get('REC_WARM', '3000')), 0); return
    if n > int(os.environ.get('REC_WAITMAX', '120')):
        log('NOT READY, record anyway'); later(sample, 100, 0); return
    later(wait_ready, 1000, n + 1)
@safe
def sample(i):
    o = op(OUTOP); o.cook(force=True); o.save(OUT + 'r%04d.jpg' % i); R['n'] = i + 1
    if i % 20 == 0: R['fps_eng'] = ch('/project1/osc_raw', 'eng_fps'); dump()
    if i + 1 < N: later(sample, MS, i + 1); return
    fin()
def fin():
    try:
        R['errors'] = op('/project1').errors(recurse=True)[:1500]
        e = op('/project1/engine')
        if e is not None and e.op('core') is not None: e.op('core').module.stop(force=True)
    except Exception: R['exc2'] = traceback.format_exc()
    R['stage'] = 'done'; dump()
run('args[0]()', go, delayFrames=30)
