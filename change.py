"""Interactive password rotation for the isolated MEP 18 installation only."""
import fcntl
import getpass
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path('/opt/mep-demo18')
GATE = ROOT / 'gate'
PASSWORD = ROOT / 'private/presenter'
AUTH = Path('/etc/nginx/mep18-demo.htpasswd')
TARGETS = [('mep18-live', 'LIVE_DEMO'), ('mep18-reference', 'REFERENCE')]

def choose(name, exclude):
    while True:
        value = getpass.getpass(name + ' - new password (14+ characters): ')
        if not (14 <= len(value) <= 64 and value.isascii() and value.isprintable()
                and value.strip() == value and value not in exclude and len(set(value)) >= 6):
            print('Use 14-64 printable English characters, different from the other passwords.')
        elif getpass.getpass('Confirm: ') == value:
            return value
        else:
            print('Mismatch. Try again.')

def replace(path, value):
    info = path.stat()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write((value + '\n').encode())
            f.flush()
            os.fchown(f.fileno(), info.st_uid, info.st_gid)
            os.fchmod(f.fileno(), info.st_mode & 0o777)
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)

def apply(container, db):
    code = """from pathlib import Path
if env.cr.dbname != %r or env['ir.config_parameter'].sudo().get_param('mep.isolated') != 'yes':
    raise RuntimeError('Wrong database')
user = env.ref('base.user_admin')
if user.login != 'presenter':
    raise RuntimeError('Unexpected account')
user.write({'password': Path('/private/presenter').read_text().strip()})
env.cr.commit()
""" % db
    subprocess.run(['docker','exec','-i',container,'odoo','shell','-c','/private/odoo.conf',
                    '--no-http','-d',db,'--log-level=error'],input=code,text=True,check=True)
    subprocess.run(['docker','exec',container,'python3','/code/webtest.py',db,'8069'],check=True)

def main():
    if os.geteuid() or not sys.stdin.isatty():
        sys.exit('Use the private root console.')
    os.umask(0o077)
    lock = (ROOT / 'https.lock').open('a')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if any(p.is_symlink() or not p.is_file() for p in (GATE,PASSWORD,AUTH)):
        sys.exit('Unexpected installation.')
    if not AUTH.read_text().startswith('demo:') or len(AUTH.read_text().splitlines()) != 1:
        sys.exit('Unexpected gateway configuration.')
    old = PASSWORD.read_text().strip()
    previous = GATE.read_text().strip()
    print('Input is hidden. Use two different passphrases.')
    gate = choose('1. demo', [old, previous])
    hashed = subprocess.check_output(['openssl','passwd','-6','-stdin'], input=gate+'\n',text=True).strip()
    if not hashed.startswith('$6$'):
        sys.exit('Hash error')
    replace(AUTH,'demo:'+hashed)
    replace(GATE,gate)
    print('Gateway demo changed. Open a private browser window.')
    new = choose('2. presenter', [old, previous, gate])
    attempted = []
    try:
        replace(PASSWORD,new)
        for target in TARGETS:
            attempted.append(target)
            apply(*target)
    except BaseException:
        print('Gateway stays changed. Attempting presenter rollback.')
        replace(PASSWORD,old)
        for target in attempted:
            try:
                apply(*target)
            except Exception:
                print('Check presenter login on', target[1])
        raise
    print('PASS - presenter verified on both databases. Keep both passwords private.')

if __name__ == '__main__':
    main()
