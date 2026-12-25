#!/bin/bash
set -Eeuo pipefail
umask 077
self=$(realpath "$0")
root=/opt/mep-demo18
net=mep18-demo-only
pg=mep18-demo-db
fail(){ echo "$*" >&2; exit 1; }
[[ $EUID == 0 ]] || fail "Run as root on Hetzner"
for util in docker curl openssl python3 tar; do command -v "$util" >/dev/null || fail "Missing $util"; done
[[ ! -e $root ]] || fail "Existing $root left untouched"
! docker network inspect "$net" >/dev/null 2>&1 || fail "Network exists"
for n in "$pg" mep18-live mep18-reference; do
 ! docker container inspect "$n" >/dev/null 2>&1 || fail "Existing container $n"
done
[[ $(awk '/MemAvailable/{print $2}' /proc/meminfo) -gt 3100000 ]] || fail 'Insufficient free RAM'
[[ $(df -Pk /opt | awk 'END{print $4}') -gt 12582912 ]] || fail 'Insufficient disk'
mapfile -t candidates < <(docker ps --format '{{.Image}}' | grep -Ei 'odoo[-_:]?18.*enterprise' | sort -u)
[[ ${#candidates[@]} == 1 ]] || fail "Expected one running Odoo 18 Enterprise image"
image=$(docker image inspect -f '{{.Id}}' "${candidates[0]}")
dbimage=$(docker image inspect -f '{{.Id}}' postgres:16)
probe(){ docker run --rm --network none --read-only --tmpfs /tmp --cap-drop ALL --entrypoint "$1" "$image" "${@:2}"; }
version=$(probe odoo --version)
echo "$version"
[[ $version == *18.0+e* ]] || fail "Enterprise 18 required"
uid=$(probe id -u odoo)
[[ $uid -gt 0 ]] || fail 'Non-root Odoo user required'
probe python3 -c 'import odoo,os,sys
from odoo.tools import config
config.parse_config(["--config=/dev/null"])
from odoo.modules.module import initialize_sys_path,get_module_path
initialize_sys_path()
p=get_module_path("web_enterprise")
print("Enterprise addon:",p)
if not p or not os.path.isfile(p+"/__manifest__.py"):sys.exit("Enterprise files absent from standalone image. No deployment.")'
if command -v nginx >/dev/null; then
 nginx -t
 nginx -T 2>/dev/null | awk '/server_name/ && /mep[.]/{print "Existing MEP server name found. No routing changes."}' 
fi
[[ ${1:-} == install ]] || { echo 'Preflight OK. No deployment.'; exit 0; }
mkdir -m700 "$root"
cd "$root"
trap 'echo "Stopped at line $LINENO. Check /opt/mep-demo18/build.log privately. No Nginx changes."' ERR
mkdir src private files backups
awk '/^__MEP_ARCHIVE__$/ {send=1;next} send' "$self" | base64 -d | tar xz -C src
chmod -R a+rX src
openssl rand -hex 32 > private/presenter
openssl rand -hex 32 > pgpass
chown "$(docker run --rm --network none --entrypoint id "$dbimage" -u postgres)" pgpass
chmod 0400 pgpass
openssl rand -hex 32 > apppass
cat >private/odoo.conf <<EOF
[options]
admin_passwd = $(openssl rand -hex 40)
db_host = $pg
db_user = mep
db_password = $(cat apppass)
data_dir = /data
addons_path = /code/addons
max_cron_threads = 0
list_db = False
smtp_server = 127.0.0.1
smtp_port = 1
http_interface = 0.0.0.0
workers = 0
EOF
chown -R "$uid" files private
docker network create --internal "$net" >/dev/null
docker run -d --name "$pg" --network "$net" --memory 1g --cpus 1 --restart unless-stopped -v "$root/pgdata:/var/lib/postgresql/data" -v "$root/pgpass:/run/dbpass:ro" -e POSTGRES_PASSWORD_FILE=/run/dbpass "$dbimage" >>build.log
db(){ docker exec -i "$pg" "$@"; }
for i in {1..60}; do db pg_isready -h 127.0.0.1 -U postgres >/dev/null && break; sleep 1; done
db pg_isready -h 127.0.0.1 -U postgres
db psql -U postgres -v ON_ERROR_STOP=1 >>build.log <<SQL
CREATE ROLE mep LOGIN PASSWORD '$(cat apppass)';
CREATE DATABASE "LIVE_DEMO" OWNER mep;
SQL
args=(--network "$net" --user "$uid" --security-opt no-new-privileges --cap-drop ALL --cpus 1.5 --memory 2g -v "$root/src:/code:ro" -v "$root/files:/data" -v "$root/private:/private" -w /code -e PGHOST=/private -e PYTHONDONTWRITEBYTECODE=1 --entrypoint odoo)
job(){ docker run --rm -i "${args[@]}" "$image" "$@" >>build.log 2>&1; }
shelljob(){ echo "$1 $2"; job shell -c /private/odoo.conf -d "$1" --no-http <"src/$2"; }
initdbdemo(){ job -c /private/odoo.conf -d LIVE_DEMO -i "$1" --without-demo=all --no-http --stop-after-init </dev/null; }
snapshot(){ db pg_dump -U postgres -Fc "$1" >"backups/$2.dump"; tar czf "backups/$2.tgz" -C "files/filestore/$1" .; }
clone(){ db createdb -U postgres -O mep "$1"; db pg_restore -U postgres -d "$1" --exit-on-error --single-transaction <"backups/$2.dump"; mkdir "files/filestore/$1"; tar xzf "backups/$2.tgz" -C "files/filestore/$1"; chown -R "$uid" "files/filestore/$1"; }
echo 'Installing Enterprise 18 in isolated database'
initdbdemo web_enterprise,sale_management,project,sale_project,purchase,stock,purchase_stock,hr,hr_timesheet,hr_expense,account,sale_timesheet,stock_account,hr_attendance,hr_holidays
shelljob LIVE_DEMO setup.py
snapshot LIVE_DEMO before
initdbdemo mep_demo_seed
shelljob LIVE_DEMO load.py
shelljob LIVE_DEMO arabic.py
snapshot LIVE_DEMO base
clone REFERENCE base
shelljob REFERENCE load.py
snapshot REFERENCE completed
clone MEP_TEST completed
shelljob MEP_TEST load.py
shelljob MEP_TEST security_test.py
shelljob MEP_TEST return_test.py
shelljob MEP_TEST partial_test.py
sha256sum backups/* >checksums
serve(){
 docker run -d --name "$1" --restart unless-stopped "${args[@]}" "$image" -c /private/odoo.conf -d "$2" --db-filter="^$2$" >>build.log
 ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$1")
 [[ -n $ip ]]
 for i in {1..60}; do curl --noproxy '*' -fs "http://$ip:8069/web/health" >/dev/null && break; sleep 1; done
 docker exec "$1" python3 /code/webtest.py "$2" 8069
 echo "$2 private upstream $ip:8069"
}
serve mep18-live LIVE_DEMO
serve mep18-reference REFERENCE
echo 'Private deployment passed. No published ports or changes to Nginx.'
exit 0
__MEP_ARCHIVE__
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
