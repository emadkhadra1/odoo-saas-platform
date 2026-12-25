#!/bin/bash
# Only for the two isolated containers created by install.sh.
set -Eeuo pipefail
umask 077
die(){ echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || die "Root required"
zone=${1:-}
[[ $zone =~ ^[a-z0-9-]+(\.[a-z0-9-]+)+$ ]] || die "Supply the parent DNS zone"
live=mep.$zone
ref=mep-ref.$zone
root=/opt/mep-demo18
cd "$root"
for tool in nginx openssl certbot curl docker python3 flock; do command -v "$tool" >/dev/null || die "Missing $tool"; done
exec 9>https.lock
flock -n 9 || die 'Another setup is running'
conf=/etc/nginx/sites-enabled/mep18-demo.conf
ht=/etc/nginx/mep18-demo.htpasswd
web=/var/www/mep18-acme
[[ -d /etc/nginx/sites-enabled && -s private/presenter && -f private/odoo.conf ]] || die 'Missing demo setup'
[[ ! -e $conf && ! -L $conf && ! -e $ht && ! -L $ht ]] || die 'Existing site or password file. Stopped.'
[[ -d /etc/letsencrypt/accounts/acme-v02.api.letsencrypt.org/directory ]] || die 'Existing authorized Certbot account required'
work=$(mktemp -d "$root/https.XXXXXXXX")
echo "Private audit directory: $work"
nginx -T >"$work/nginx.before"
python3 - "$work/nginx.before" "$live" "$ref" <<'PY'
import sys,re,socket,subprocess,json
text=open(sys.argv[1]).read()
names=re.findall(r'\bserver_name\s+([^;]+);',re.sub(r'#[^\n]*','',text))
local={i['local'] for n in json.loads(subprocess.check_output(['ip','-j','addr'])) for i in n.get('addr_info',[])}
for host in sys.argv[2:]:
    if any(host in s.lower().replace('"','').replace("'","").split() for s in names):sys.exit("Existing exact server name: "+host)
    addresses={x[4][0] for x in socket.getaddrinfo(host,80,type=socket.SOCK_STREAM)}
    if not addresses or not addresses<=local:sys.exit("DNS does not point exclusively here: "+host)
    print("DNS OK",host)
PY
upstream(){
 local addr
 addr=$(docker inspect -f '{{with index .NetworkSettings.Networks "mep18-demo-only"}}{{.IPAddress}}{{end}}' "$1")
 [[ $addr =~ ^[0-9]+(\.[0-9]+){3}$ ]] || die "No private IP for $1"
 curl --noproxy '*' --fail --silent --max-time 10 "http://$addr:8069/web/health" | grep -q pass || die "Health failed: $1"
 echo "$addr"
}
liveip=$(upstream mep18-live)
refip=$(upstream mep18-reference)
[[ $liveip != "$refip" ]] || die 'Upstream conflict'
worker=$(awk '$1=="user"{gsub(";","",$2);print $2;exit}' "$work/nginx.before")
group=$(id -gn "${worker:-www-data}")
cp -p private/odoo.conf "$work/odoo.before"
[[ ! -L $web ]] || die "Unexpected link"
mkdir -p -m755 "$web/.well-known/acme-challenge"
chmod 755 "$web" "$web/.well-known" "$web/.well-known/acme-challenge"
rollback(){
 local code=$?
 trap - EXIT
 if ((code!=0));then
   echo 'HTTPS verification failed. Withdrawing only the new demo route.'
   if [[ -L $conf && $(readlink "$conf") == "$work/site" ]]; then
     unlink "$conf"
     nginx -t && systemctl reload nginx
   fi
   if [[ -e $ht && $ht -ef "$work/ht" ]]; then unlink "$ht"; fi
 fi
 exit "$code"
}
trap rollback EXIT
cat >"$work/site" <<EOF
server {
 listen 80;
 listen [::]:80;
 server_name $live $ref;
 location ^~ /.well-known/acme-challenge/ { root $web; }
 location / { return 301 https://\$host\$request_uri; }
}
EOF
ln -s "$work/site" "$conf"
apply(){
 nginx -t
 systemctl reload nginx
 sleep 2
}
apply
token=$(openssl rand -hex 16)
echo "$token" >"$web/.well-known/acme-challenge/$token"
chmod 644 "$web/.well-known/acme-challenge/$token"
for host in "$live" "$ref";do
 [[ $(curl --noproxy '*' --max-time 10 -fsS --resolve "$host:80:127.0.0.1" "http://$host/.well-known/acme-challenge/$token") == "$token" ]] || die "ACME route failed: $host"
done
unlink "$web/.well-known/acme-challenge/$token"
cert=mep18-demo-$zone
certbot certonly --webroot -w "$web" --non-interactive --keep-until-expiring --cert-name "$cert" -d "$live" -d "$ref" --deploy-hook 'nginx -t && systemctl reload nginx'
ssl=/etc/letsencrypt/live/$cert
for host in "$live" "$ref";do openssl x509 -in "$ssl/fullchain.pem" -checkhost "$host" -noout; done
if [[ ! -s gate ]];then openssl rand -hex 12 >gate;fi
printf 'demo:%s\n' "$(openssl passwd -6 -stdin <gate)" >"$work/ht"
chgrp "$group" "$work/ht"
chmod 640 "$work/ht"
ln "$work/ht" "$ht"
if ! grep -Eiq '^proxy_mode[[:space:]]*=[[:space:]]*true' private/odoo.conf;then
 if grep -Eq '^proxy_mode[[:space:]]*=' private/odoo.conf; then die 'Check existing proxy_mode';fi
 printf '\nproxy_mode = True\n' >>private/odoo.conf
 for app in mep18-live mep18-reference;do
   docker restart "$app" >/dev/null
   for i in {1..60};do if (upstream "$app") >/dev/null 2>&1; then break;fi;sleep 1;done
   upstream "$app" >/dev/null
 done
fi
site(){
 cat >>"$work/site" <<EOF
server {
 listen 443 ssl;
 listen [::]:443 ssl;
 server_name $1;
 ssl_certificate $ssl/fullchain.pem;
 ssl_certificate_key $ssl/privkey.pem;
 auth_basic "MEP Demo";
 auth_basic_user_file $ht;
 client_max_body_size 32m;
 location ~* ^/(web/database|xmlrpc|jsonrpc|doc|web/db|web/become)(/|$) { return 404; }
 location / {
   proxy_pass http://$2:8069;
   proxy_http_version 1.1;
   proxy_set_header Host $1;
   proxy_set_header X-Forwarded-Host $1;
   proxy_set_header X-Forwarded-Proto https;
   proxy_set_header X-Forwarded-For \$remote_addr;
   proxy_set_header X-Real-IP \$remote_addr;
   proxy_set_header Authorization "";
   proxy_set_header Upgrade \$http_upgrade;
   proxy_set_header Connection \$mep18_connection;
   proxy_read_timeout 180s;
   proxy_redirect off;
 }
}
EOF
}
echo 'map $http_upgrade $mep18_connection { default upgrade; "" close; }' >>"$work/site"
newlive=$(upstream mep18-live)
newref=$(upstream mep18-reference)
site "$live" "$newlive"
site "$ref" "$newref"
apply
python3 - "$live" "$ref" <<'PY'
from pathlib import Path
import sys,ssl,base64,http.client,json,socket
gate=Path('gate').read_text().strip()
auth='Basic '+base64.b64encode(('demo:'+gate).encode()).decode()
for host,db in zip(sys.argv[1:],['LIVE_DEMO','REFERENCE']):
 def call(path,login=False,body=None):
    c=http.client.HTTPSConnection(host,timeout=60,context=ssl.create_default_context())
    c._create_connection=lambda *a,**kw:socket.create_connection(('127.0.0.1',443),timeout=60)
    headers={'Authorization':auth} if login else {}
    if body:headers['Content-Type']='application/json'
    c.request('POST' if body else 'GET',path,body,headers)
    r=c.getresponse()
    data=r.read()
    c.close()
    return r.status,data
 assert call('/web/login')[0]==401,'Gateway protection failed'
 assert call('/web/database/manager',True)[0]==404,'Database manager exposed'
 assert call('/web/login',True)[0]==200,'Login page failed'
 payload=json.dumps(dict(jsonrpc='2.0',method='call',params=dict(db=db,login='presenter',password=Path('private/presenter').read_text().strip())))
 result=json.loads(call('/web/session/authenticate',True,payload)[1]).get('result') or {}
 assert result.get('uid') and result.get('db')==db,'Authentication failed'
 print('PASS',db,'https://'+host+'/web/login')
PY
echo 'TLS and access checks passed. Keep passwords private.'
