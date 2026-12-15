# usage: python3 -I eval_one.py ID ARM|gold  -> prints JSON {id,arm,applied,f2p_pass,...}
import json,sys,re,os,subprocess,tempfile,urllib.request,urllib.error
H=os.path.dirname(os.path.abspath(__file__));i,arm=sys.argv[1],sys.argv[2]
import time
BASE='https://datasets-server.huggingface.co/rows?dataset=SWE-bench-Live/SWE-bench-Live&config=default&split=full'
def page(off,ln):
  for k in range(6):
    try: return json.load(urllib.request.urlopen(f'{BASE}&offset={off}&length={ln}',timeout=60))['rows']
    except urllib.error.HTTPError as e:
      if e.code not in (429,500,502,503,504): raise
      time.sleep(15*(k+1))
  raise RuntimeError('rate limited')
row=None
for off in range(0,1888,100):
  try: rows=page(off,min(100,1888-off))
  except urllib.error.HTTPError: rows=[x for k in range(off,off+min(100,1888-off)) for x in page(k,1)]  # 422 for offsets 900-949 with length>1
  for r in rows:
    if r['row']['instance_id']==i: row=r['row'];break
  if row:break
w=tempfile.mkdtemp(prefix='ev',dir='/tmp');os.chmod(w,0o777)
open(w+'/test.patch','w').write(row['test_patch'])
if arm=='gold': open(w+'/model.patch','w').write(row['patch']);edits=None
else:
  j=json.load(open(f'{H}/out/{arm}/{i}.json'))
  if 'diff' in j: open(w+'/model.patch','w').write(j['diff']);edits=None  # diff mode (tool-using arms TA/TB)
  else:
    out=j['out']
    edits=re.findall(r'<<<<<<< SEARCH(?: (\S+))?\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE',out,re.S)
    json.dump(edits,open(w+'/edits.json','w'))
f2p=json.loads(row['FAIL_TO_PASS']) if isinstance(row['FAIL_TO_PASS'],str) else row['FAIL_TO_PASS']
files=sorted({t.split('::')[0] for t in f2p})
open(w+'/run.py','w').write('''
import json,os,subprocess,sys
os.chdir("/testbed");ap=0
if os.path.exists("/w/edits.json"):
  for p,s,r in json.load(open("/w/edits.json")):
    cands=[p] if p and os.path.exists(p) else subprocess.run("git ls-files",shell=True,capture_output=True,text=True).stdout.split()
    for f in cands:
      t=open(f).read()
      if s in t: open(f,"w").write(t.replace(s,r,1));ap+=1;break
else:
  ap=1 if subprocess.run("git apply /w/model.patch",shell=True).returncode==0 else 0
print("APPLIED",ap)
print("TP",subprocess.run("git apply /w/test.patch",shell=True).returncode)
r=subprocess.run(["python","-m","pytest","-x","-q","-rA"]+%r,capture_output=True,text=True)
print(r.stdout[-3000:])
'''%(files,))
cmd=['docker','run','--rm','-v',w+':/w',f"starryzhang/sweb.eval.x86_64.{i.replace('__','_1776_').lower()}",'bash','-lc','source /opt/miniconda3/bin/activate testbed 2>/dev/null; python /w/run.py']
p=subprocess.run(cmd,capture_output=True,text=True,timeout=1500)
o=p.stdout+p.stderr;os.makedirs(H+"/logs",exist_ok=True);open(f"{H}/logs/{i}.{arm}.log","w").write(o);print(o[-2500:])
passed=all(re.search(r'PASSED '+re.escape(t),o) for t in f2p)
print(json.dumps({'id':i,'arm':arm,'f2p_pass':passed,'applied':'APPLIED 0' not in o}))
