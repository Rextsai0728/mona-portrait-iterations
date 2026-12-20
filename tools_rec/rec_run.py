# rec_run.py <src.toe> <outdir> <timeout> ：用 run_td_test.make_boot 把 rec_td.py 注入「歷史 toe 的副本」後開 TD；只砍自己開的 PID
import json, os, subprocess, sys, time
sys.path.insert(0, 'C:/Users/21123/project7_switch/test'); import run_td_test as R
src, out, timeout = sys.argv[1], sys.argv[2].replace(chr(92), '/').rstrip('/') + '/', float(sys.argv[3])
here = os.path.dirname(os.path.abspath(__file__)).replace(chr(92), '/')
os.makedirs(out, exist_ok=True)
for f in os.listdir(out):
    if f.endswith('.jpg') or f == 'result.json': os.remove(out + f)
r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq TouchDesigner.exe', '/NH'], capture_output=True, text=True)
if 'TouchDesigner.exe' in r.stdout:
    print('TD already running -> skip (不關使用者的 TD)'); sys.exit(3)
envs = {k: v for k, v in os.environ.items() if k.startswith(('REC_', 'T_'))}; envs['T_OUT'] = out
open(out + '_wrap.py', 'w', encoding='utf-8').write("import os\nos.environ.update(%r)\nexec(open(%r, encoding='utf-8').read(), globals())\n" % (envs, here + '/rec_td.py'))
R.make_boot(src.replace(chr(92), '/'), out + '_wrap.py', out + 'run.toe')
p = subprocess.Popen([R.BIN + 'TouchDesigner.exe', (out + 'run.toe').replace('/', chr(92))])
t0 = time.time(); done = False
while time.time() - t0 < timeout:
    try:
        if json.load(open(out + 'result.json', encoding='utf-8')).get('stage') == 'done': done = True; break
    except Exception: pass
    if p.poll() is not None: break
    time.sleep(1)
time.sleep(2)
if p.poll() is None: p.kill()
print('done' if done else 'NOT DONE', '%.0fs' % (time.time() - t0))
try: print(open(out + 'result.json', encoding='utf-8').read()[:1500])
except Exception: print('no result')
