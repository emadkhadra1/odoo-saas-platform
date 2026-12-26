"""Remove the extra HTTP prompt only from the two MEP demo sites."""
from pathlib import Path
import fcntl, os, re, subprocess, tempfile, time, socket, http.client, json

root = Path('/opt/mep-demo18')
link = Path('/etc/nginx/sites-enabled/mep18-demo.conf')
targets = [('mep18-live','LIVE_DEMO'), ('mep18-reference','REFERENCE')]

def edit(text):
    gate = ' auth_basic "MEP Demo";\n auth_basic_user_file /etc/nginx/mep18-demo.htpasswd;'
    guard = ' location ~* ^/(web/database|xmlrpc|jsonrpc|doc|web/db|web/become)(/|$) { return 404; }'
    if text.count(guard)!=2 or text.count(gate)!=2 or text.count('listen 443 ssl;')!=2:
        raise SystemExit('Unexpected site configuration or already updated. No change.')
    return text.replace(gate, ' auth_basic off;').replace(guard, guard+'\n location ~* ^/web/signup(/|$) { return 404; }')

def call(host,path,body=None):
    c=http.client.HTTPSConnection(host,timeout=45)
    c._create_connection=lambda *a,**kw: socket.create_connection(('127.0.0.1',443),timeout=45)
    try:
        c.request('POST' if body else 'GET',path,body,{'Content-Type':'application/json'} if body else {})
        r=c.getresponse()
        return r.status,r.read()
    finally:
        c.close()

def reload():
    subprocess.run(['nginx','-t'],check=True)
    subprocess.run(['systemctl','reload','nginx'],check=True)
    time.sleep(2)

def main():
    os.umask(0o077)
    lock=(root/'https.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    site=link.resolve(strict=True)
    if not link.is_symlink() or site.parent.parent!=root or not site.parent.name.startswith('https.') or site.name!='site':
        raise SystemExit('Unexpected site path')
    old=site.read_text()
    new=edit(old)
    hosts=re.findall(r'^ server_name (mep(?:-ref)?\.[a-z0-9.-]+);$',old,re.M)
    if len(hosts)!=2 or hosts[1]!='mep-ref.'+hosts[0][4:] or not hosts[0].startswith('mep.'):
        raise SystemExit('Unexpected host names')
    password=(root/'private/presenter').read_text().strip()
    for host,(app,db) in zip(hosts,targets):
        if call(host,'/web/login')[0]!=401:
            raise SystemExit('Expected a protected gateway on '+host)
        code="""if env.cr.dbname != %r or env['ir.config_parameter'].sudo().get_param('mep.isolated')!='yes':
    raise RuntimeError('Not a demo database')
env['ir.config_parameter'].sudo().set_param('auth_signup.invitation_scope','b2b')
env.cr.commit()
""" % db
        subprocess.run(['docker','exec','-i',app,'odoo','shell','-c','/private/odoo.conf','-d',db,'--no-http','--log-level=error'],text=True,input=code,check=True)
    with tempfile.NamedTemporaryFile(dir=site.parent,delete=False,prefix='before-single-',mode='w') as backup:
        backup.write(old)
    print('Gateway backup:',backup.name)
    with tempfile.NamedTemporaryFile(dir=site.parent,delete=False,mode='w') as f:
        f.write(new)
    try:
        os.replace(f.name,site)
        reload()
        for host,(_,db) in zip(hosts,targets):
            status,page=call(host,'/web/login')
            if status!=200 or b'name="login"' not in page or b'name="password"' not in page:
                raise RuntimeError('Login form failed: '+host)
            for path in ['/web/database/manager','/web/signup']:
                if call(host,path)[0]!=404:
                    raise RuntimeError('Unexpected access: '+path)
            data=json.dumps(dict(jsonrpc='2.0',method='call',params=dict(db=db,login='presenter',password=password)))
            result=json.loads(call(host,'/web/session/authenticate',data)[1]).get('result') or {}
            if not result.get('uid') or result.get('db')!=db:
                raise RuntimeError('Odoo login failed: '+host)
            print('PASS',db,'https://'+host+'/web/login')
    except BaseException:
        os.replace(backup.name,site)
        reload()
        print('Original gateway restored. Signup remains invitation-only.')
        raise
if __name__=='__main__':
    main()
