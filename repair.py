"""Check only the MEP demo services and refresh stale private upstreams."""
import base64,fcntl,http.client,ipaddress,json,os,re,socket,subprocess,tempfile,time
from pathlib import Path
root=Path('/opt/mep-demo18')
site=Path('/etc/nginx/sites-enabled/mep18-demo.conf')
network='mep18-demo-only'
targets=[('mep18-reference','REFERENCE','mep-ref'),('mep18-live','LIVE_DEMO','mep')]
def run(*args):
    return subprocess.check_output(args,text=True,timeout=45).strip()
def check(ok,reason):
    if not ok: raise RuntimeError(reason)
def info(name):
    obj=json.loads(run('docker','inspect','--type','container',name))[0]
    check(network in obj['NetworkSettings']['Networks'],'Unexpected network: '+name)
    return obj
def ensure(name):
    state=info(name)['State']['Status']
    print(name,state,flush=True)
    if state in ('created','exited'): run('docker','start',name)
    elif state!='running': raise RuntimeError(name+' '+state)
def address(name):
    ip=info(name)['NetworkSettings']['Networks'][network]['IPAddress']
    check(ipaddress.IPv4Address(ip).is_private,'Not a private IP')
    return ip
def ready(ip):
    for _ in range(12):
        conn=http.client.HTTPConnection(ip,8069,timeout=4)
        try:
            conn.request('GET','/web/login')
            resp=conn.getresponse()
            if resp.status==200 and b'name="login"' in resp.read(): return True
        except (OSError,http.client.HTTPException): pass
        finally: conn.close()
        time.sleep(2)
    return False
def route(text,prefix,ip):
    matches=list(re.finditer(r'(?m)^ server_name ('+re.escape(prefix)+r'\.[a-z0-9.-]+);$',text))
    check(len(matches)==1,'Unexpected hostname count for '+prefix)
    m=matches[0]
    end=text.index('\n}',m.end())
    sub=text[m.end():end]
    rx=r'(?m)^( +proxy_pass http://)([0-9.]+)(:8069;)$'
    old=re.findall(rx,sub)
    check(len(old)==1 and ipaddress.IPv4Address(old[0][1]).is_private,'Unexpected proxy settings')
    print(m[1],old[0][1],'->',ip,flush=True)
    return text[:m.end()]+re.sub(rx,lambda x:x[1]+ip+x[3],sub)+text[end:],m[1]
def reload():
    subprocess.run(['nginx','-t'],check=True)
    subprocess.run(['systemctl','reload','nginx'],check=True)
    time.sleep(2)
def https(host,db,protected):
    headers={}
    if protected:
        key='demo:'+(root/'gate').read_text().strip()
        headers['Authorization']='Basic '+base64.b64encode(key.encode()).decode()
    def request(path,data=None):
        c=http.client.HTTPSConnection(host,timeout=30)
        c._create_connection=lambda *a,**kw:socket.create_connection(('127.0.0.1',443),timeout=30)
        try:
            c.request('POST' if data else 'GET',path,data,headers)
            r=c.getresponse()
            return r.status,r.read()
        finally:c.close()
    status,page=request('/web/login')
    check(status==200 and b'name="login"' in page,'HTTPS login status '+str(status))
    check(request('/web/database/manager')[0]==404,'DB manager guard failed')
    print('LOGIN PAGE OK',host,flush=True)
    headers['Content-Type']='application/json'
    data=json.dumps(dict(jsonrpc='2.0',method='call',params=dict(db=db,login='presenter',password=(root/'private/presenter').read_text().strip())))
    status,body=request('/web/session/authenticate',data)
    res=json.loads(body).get('result') or {}
    if not (res.get('uid') and res.get('db')==db):
        print('Presenter verification failed:',db)
        return False
    print('PASS',db,'https://'+host+'/web/login',flush=True)
    return True
def main():
    os.umask(0o077)
    check(os.geteuid()==0,'Run in Hetzner root console')
    lock=(root/'https.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    path=site.resolve(strict=True)
    check(site.is_symlink() and path.parent.parent==root and path.parent.name.startswith('https.') and path.name=='site','Unknown site path')
    old=new=path.read_text()
    check(old.count('proxy_pass ')==2,'Unexpected upstream count')
    protected='auth_basic "MEP Demo";' in old
    db='mep18-demo-db'
    ensure(db)
    for i in range(30):
        if not subprocess.call(['docker','exec',db,'pg_isready','-q','-U','postgres','-d','REFERENCE']):break
        time.sleep(1)
    else: raise RuntimeError('Demo PostgreSQL unavailable')
    probes=[]
    for name,key,prefix in targets:
        ensure(name)
        obj=info(name)
        check(key in obj['Config']['Cmd'],'Unexpected DB for '+name)
        ip=address(name)
        if not ready(ip):
            print('Restarting unhealthy demo app only:',name,flush=True)
            run('docker','restart',name)
            ip=address(name)
            check(ready(ip),'Odoo not ready: '+name)
        new,host=route(new,prefix,ip)
        probes.append((host,key))
    if new!=old:
        with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False,prefix='pre-repair-') as backup:
            backup.write(old)
        with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',delete=False) as tmp:
            tmp.write(new)
        try:
            os.replace(tmp.name,path)
            reload()
        except BaseException:
            os.replace(backup.name,path)
            reload()
            raise
    else:print('No stale IPs. Nginx unchanged.')
    results=[https(host,key,protected) for host,key in probes]
    check(all(results),'Check presenter credentials privately')
if __name__=='__main__':main()
