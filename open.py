"""Repair MEP demo menu actions without touching business records."""
import subprocess
import sys
code = """
db=env.cr.dbname
if db not in ('MEP_TEST','REFERENCE','LIVE_DEMO') or env['ir.config_parameter'].sudo().get_param('mep.isolated')!='yes':
    raise RuntimeError('Isolated demo only')
ref=env.ref
p=ref('mep_seed.MEP-001')
consult=ref('mep_seed.CONSULT-001')
orders=p.mep_contract | consult.mep_contract
if len(orders)!=2 or p.mep_contract!=ref('mep_seed.SO-MEP-001') or consult.mep_contract!=ref('mep_seed.SO-CONSULT-001'):
    raise RuntimeError('Check contract links, no edits made')
dashboard=ref('mep_project_control.dashboard')
contracts=ref('mep_demo_core.link0')
if dashboard.res_model!='project.project' or contracts.res_model!='sale.order':
    raise RuntimeError('Unexpected actions')
dashboard.write({'res_id':p.id,'view_mode':'form','view_id':ref('mep_project_control.control').id,'context':"{'create':False}"})
view=ref('mep_demo_core.demo_contract_list',raise_if_not_found=False)
if not view:
    view=env['ir.ui.view'].create(dict(name='mep.demo.contract.list',model='sale.order',priority=110,arch='''<list create="0" delete="0" default_order="amount_total desc">
    <field name="name"/><field name="client_order_ref" string="مرجع العقد"/><field name="partner_id"/>
    <field name="currency_id" column_invisible="1"/><field name="amount_untaxed"/><field name="invoice_status"/><field name="state"/>
    </list>'''))
    env['ir.model.data'].create(dict(module='mep_demo_core',name='demo_contract_list',model=view._name,res_id=view.id,noupdate=True))
contracts.write(dict(view_mode='list,form',view_id=view.id,res_id=False,domain=str([('id','in',orders.ids)]),context="{'create':False}"))
admin=ref('base.user_admin')
shown=env['sale.order'].with_user(admin).search([('id','in',orders.ids)])
if len(shown)!=2 or dashboard.res_id!=p.id or contracts.views[0][1]!='list':
    raise RuntimeError('Verification failed')
def keep(xmlid,model,vals):
    row=ref(xmlid,raise_if_not_found=False)
    if row:
        row.write(vals)
    else:
        row=env[model].create(vals)
        module,name=xmlid.split('.')
        env['ir.model.data'].create(dict(module=module,name=name,model=model,res_id=row.id,noupdate=True))
    return row
new=keep('mep_project_control.open_existing','ir.actions.act_window',dict(name='مراقبة المشروع',res_model='project.project',view_mode='form',view_id=ref('mep_project_control.control').id,res_id=p.id,context="{'create':False,'edit':False}"))
menu=ref('mep_project_control.dash')
menu.write({'action':'ir.actions.act_window,%s'%new.id,'sequence':1})
ref('mep_demo_core.menu0').write({'action':'ir.actions.act_window,%s'%contracts.id})
# A saved /new URL overrides res_id even after reloading. Normalize only these dashboard URLs.
paths=['/odoo/action-%d/new'%i for i in (dashboard.id,new.id)]
paths.append('/odoo/action-mep_project_control.dashboard/new')
import json
arch='''<xpath expr="//t[@t-set='head_web']" position="inside">
<script type="text/javascript">
if (%s.includes(window.location.pathname)) {
    window.location.replace('/odoo/action-%d/%d' + window.location.search);
}
</script>
</xpath>'''%(json.dumps(paths),new.id,p.id)
keep('mep_project_control.saved_dashboard_route','ir.ui.view',dict(type='qweb',name='MEP saved dashboard route',key='mep_project_control.saved_dashboard_route',inherit_id=ref('web.webclient_bootstrap').id,arch=arch))
if menu.action!=new or new.res_id!=p.id or not p.with_user(admin).has_access('read'):
    raise RuntimeError('Dashboard check failed')
env.registry.clear_cache()
env.cr.commit()
env.registry.signal_changes()
print('PASS',db,'contracts',len(shown),'menu',menu.id,'old',dashboard.id,'active',new.id,'project',p.id,flush=True)
"""
if __name__=='__main__':
    for app,db in [('mep18-reference','MEP_TEST'),('mep18-reference','REFERENCE'),('mep18-live','LIVE_DEMO')]:
        subprocess.run(['docker','exec','-i',app,'odoo','shell','-c','/private/odoo.conf','-d',db,'--no-http','--log-level=error'],input=code,text=True,check=True)
