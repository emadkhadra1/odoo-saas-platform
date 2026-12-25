# MEP demo for Odoo 18
Private-network demo only. Requires a licensed, self-contained Enterprise 18 Docker image already running with a tag containing odoo18-enterprise, PostgreSQL 16 image, Linux Docker and a fresh /opt/mep-demo18. No Odoo binaries, credentials or database dumps are distributed. Synthetic examples use LYD. The business scenario was tested on Community 18. The Enterprise deployment must still pass the checks on the destination server.

Inspect the source under src and the self-contained install.sh. Run bash install.sh to check prerequisites or bash install.sh install for an isolated deployment. Use an absolute path if possible. The script creates its own Docker network, database and application containers. No ports are published. It leaves Nginx and DNS unchanged. HTTPS and access controls require separate configuration. Never expose database manager routes. Do not use for production.

The installer stores generated credentials locally under /opt/mep-demo18/private and snapshots under backups. Protect these files. On failure inspect build.log locally before retrying. Existing installations are never replaced.
