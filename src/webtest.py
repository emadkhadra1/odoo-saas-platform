import requests,sys
from pathlib import Path
db=sys.argv[1]
assert db in ('LIVE_DEMO','MEP_TEST','REFERENCE')
base='http://127.0.0.1:'+sys.argv[2]
session=requests.Session()
session.trust_env=False
for url in ['/web/health','/web/login']:
    r=session.get(base+url,timeout=60)
    print(db,url,r.status_code,flush=True)
    r.raise_for_status()
r=session.post(base+'/web/session/authenticate',json={'jsonrpc':'2.0','method':'call','params':{'db':db,'login':'presenter','password':Path('/private/presenter').read_text().strip()}},timeout=60)
assert r.json().get('result',{}).get('uid')
print(db,'presenter login OK')
