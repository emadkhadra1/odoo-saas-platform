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
env.cr.commit()
print('PASS',db,'contracts',len(shown),'dashboard /odoo/action-%s/%s'%(dashboard.id,p.id),flush=True)
"""
if __name__=='__main__':
    for app,db in [('mep18-reference','MEP_TEST'),('mep18-reference','REFERENCE'),('mep18-live','LIVE_DEMO')]:
        subprocess.run(['docker','exec','-i',app,'odoo','shell','-c','/private/odoo.conf','-d',db,'--no-http','--log-level=error'],input=code,text=True,check=True)
