import json, os
from datetime import date,timedelta
from pathlib import Path
from odoo import release,Command
assert release.version.split('+')[0]=='18.0'
db=env.cr.dbname
if db not in ('LIVE_DEMO','REFERENCE','MEP_TEST') or env['ir.config_parameter'].sudo().get_param('mep.isolated')!='yes':
    raise RuntimeError('Dedicated demo required')
env=env(context=dict(env.context,tracking_disable=True,mail_create_nosubscribe=True,no_reset_password=True))
s=json.loads(Path('demo_seed.json').read_text())
ref=env.ref
def get(k):
    return ref('mep_seed.'+k,raise_if_not_found=False)
def save(k,r):
    r.ensure_one()
    env['ir.model.data'].create(dict(module='mep_seed',name=k,model=r._name,res_id=r.id,noupdate=True))
    return r
def new(k,m,**v):
    return get(k) or save(k,env[m].create(v))
c=env.company
acl=ref('stock_account.access_stock_move_invoicing_payments')
if acl.perm_write or acl.perm_create:acl.write({'perm_write':False,'perm_create':False})
if not get('MEP_LIBYA'):
    ref('base.LYD').active=True
    c.write(dict(name=s['company']['name'],country_id=ref('base.ly').id,city='Tripoli',currency_id=ref('base.LYD').id))
    if not c.chart_template:
        env['account.chart.template'].try_loading('generic_coa',c)
    save('MEP_LIBYA',c)
assert c.currency_id.name=='LYD'
prices=new('LYD_LIST','product.pricelist',name='Demo LYD',currency_id=c.currency_id.id,company_id=c.id)
for a in s['partners']:
    new(a['key'],'res.partner',name=a['name'],is_company=True,country_id=c.country_id.id)
for a in s['employees']:
    dep=new('dep_'+a['department'],'hr.department',name=a['department'])
    new(a['key'],'hr.employee',name=a['name'],department_id=dep.id,hourly_cost=a.get('hourly_cost',0))
exec(open('roles.py').read())
for a in s['products']:
    stock=a['type']=='stockable'
    v=dict(name=a['name'],default_code=a['sku'],type='consu' if stock else 'service',is_storable=stock,
        uom_id=ref('uom.product_uom_'+a.get('uom','unit')).id,standard_price=a.get('unit_cost',0),
        list_price=a.get('sale_price',0),taxes_id=[Command.clear()],supplier_taxes_id=[Command.clear()],
        can_be_expensed=a['type']=='expense')
    if 'invoicing' in a:
        v.update(invoice_policy='delivery',service_type='milestones' if a['invoicing']=='milestone' else 'timesheet',service_tracking='no')
    new(a['sku'],'product.product',**v)
start=date(2026,12,27)
for a in s['projects']:
    k=a['key']
    partner=get(a['customer_key'])
    ana=new('ana_'+k,'account.analytic.account',name=k,plan_id=next(env["account.analytic.plan"]._get_all_plans()).id,company_id=c.id)
    sale=a['sales_order']
    line=sale['lines'][0]
    if partner.property_product_pricelist!=prices:partner.property_product_pricelist=prices
    so=new(sale['key'],'sale.order',pricelist_id=prices.id,partner_id=partner.id,client_order_ref=sale['key'],order_line=[Command.create(dict(product_id=get(line['sku']).id,product_uom_qty=line['qty'],price_unit=line['unit_price'],tax_id=[Command.clear()],analytic_distribution={str(ana.id):100}))])
    assert so.currency_id==c.currency_id
    if so.state=='draft': so.action_confirm()
    p=new(k,'project.project',name=k+' '+a['name'],user_id=get('user_PM').id,partner_id=partner.id,account_id=ana.id,allow_timesheets=True,allow_billable=True,sale_line_id=so.order_line.id,allow_milestones=bool(a.get('milestones')),date_start=start,date=start+timedelta(days=a.get('duration_days',120)))
    for i,st in enumerate(a.get('task_stages',[])):
        new('stage'+str(i),'project.task.type',name=st,sequence=i,project_ids=[Command.link(p.id)])
    for ms in a.get('milestones',[]):
        new(ms['key'],'project.milestone',name=ms['name'],project_id=p.id,sale_line_id=so.order_line.id,quantity_percentage=ms['percent']/100,deadline=start+timedelta(days=ms['planned_day']))
    for t in a['tasks']:
        v=dict(name=t['name'],user_ids=[Command.set([get('user_'+t['owner']).id])],project_id=p.id,sale_line_id=so.order_line.id)
        if 'milestone' in t: v.update(milestone_id=get(t['milestone']).id,stage_id=get('stage0').id,date_deadline=start+timedelta(days=t['end_offset_day']))
        new(t['key'],'project.task',**v)
    new('update_'+k,'project.update',project_id=p.id,name=k+' DEMO',status='on_track',date=start)
for i,t in enumerate(s['timesheets']):
    new('ts'+str(i),'account.analytic.line',project_id=get(t['project']).id,task_id=get(t['task']).id,employee_id=get(t['employee']).id,name=t['task'],unit_amount=t['hours'],date=start+timedelta(days=10+i))
dist={str(get('ana_MEP-001').id):100}
for q in s['rfqs']:
    po=new(q['key'],'purchase.order',partner_id=get(q['vendor_key']).id,origin=q['key'],order_line=[Command.create(dict(product_id=get(l['sku']).id,product_qty=l['qty'],price_unit=l['unit_price'],date_planned=start+timedelta(days=q['lead_days']),taxes_id=[Command.clear()],analytic_distribution=dist)) for l in q['lines']])
    assert po.amount_total==q['total'],po.amount_total
wh=ref('stock.warehouse0')
site=new('SITE','stock.location',name='SITE/MEP-001',location_id=wh.view_location_id.id,usage='internal',company_id=c.id)
dest=new('USE','stock.location',name='Installed DEMO',usage='customer',company_id=c.id)
print('BASE',get('SO-MEP-001').amount_total,get('SO-CONSULT-001').order_line.qty_delivered)
a=s['projects'][0]
p=get('MEP-001')
if not p.mep_code:
    p.write(dict(mep_code=a['key'],mep_site='Tripoli',mep_scope=a['scope'],mep_contract=get('SO-MEP-001').id,mep_budget=a['budget']['total']))
    get('CONSULT-001').write(dict(mep_code='CONSULT-001',mep_contract=get('SO-CONSULT-001').id))
boq=new('BOQ','mep.boq',project_id=p.id,name='BOQ-001')
for l in a['boq']:
    new('boq_'+l['sku'],'mep.boq.line',boq_id=boq.id,product_id=get(l['sku']).id,qty=l['qty'],cost=l['unit_cost'])
if not boq.approved:boq.action_approve()
mr=new('MR-001','mep.material.request',name='MR-001',project_id=p.id,task_id=get('T-ELEC').id,source_id=wh.lot_stock_id.id,site_id=site.id,destination_id=dest.id,line_ids=[Command.create(dict(item_id=get('boq_'+l['sku']).id,qty=l['qty'])) for l in s['material_request']['lines']])
if mr.state=='draft':mr.action_submit()
if mr.state=='submitted':mr.with_user(get('user_PM')).action_approve()
def bill(key,partner,sku,price):
    b=new(key,'account.move',move_type='in_invoice',partner_id=get(partner).id,invoice_date=start,ref=key,invoice_line_ids=[Command.create(dict(product_id=get(sku).id,quantity=1,price_unit=price,tax_ids=[Command.clear()],analytic_distribution=dist))])
    if b.state=='draft':b.action_post()
    return b
fin=s['financial']
sub=fin['vendor_bills'][1]
bill(sub['key'],sub['vendor'],sub['sku'],sub['unit_price'])
x=fin['expense']
expense=new(x['key'],'hr.expense',name=x['key'],employee_id=get(x['employee']).id,product_id=get(x['sku']).id,date=start,quantity=1,price_unit=x['total'],tax_ids=[Command.clear()],analytic_distribution=dist)
sheet=new('SHEET','hr.expense.sheet',name='DEMO SITE',employee_id=expense.employee_id.id,expense_line_ids=[Command.link(expense.id)])
if sheet.state=='draft':sheet.action_submit_sheet()
if sheet.state=='submit':sheet.action_approve_expense_sheets()
assert expense.state=='approved',expense.state
def finish(pick):
    if pick.state!='done':
        pick.action_assign()
        for m in pick.move_ids:
            m.quantity=m.product_uom_qty
            m.picked=True
        pick.button_validate()
    assert pick.state=='done',pick.state
if db!='LIVE_DEMO':
    po=get('RFQ-B')
    if po.state=='draft':po.button_confirm()
    finish(po.picking_ids)
    mr.action_transfer()
    finish(mr.transfer_id)
    mr.action_issue()
    finish(mr.issue_id)
    if not po.invoice_ids:po.action_create_invoice()
    mat=po.invoice_ids
    if mat.state=='draft':
        mat.invoice_date=start
        mat.action_post()
    if not get('BILL-MAT-01'):save('BILL-MAT-01',mat)
    assert mat.amount_total==50000
    ms=get(fin['invoice']['milestone'])
    if not ms.is_reached:ms.is_reached=True
    so=get('SO-MEP-001')
    inv=get('INV-MEP-01') or save('INV-MEP-01',so.invoice_ids or so._create_invoices())
    if inv.state=='draft':
        inv.invoice_date=start+timedelta(days=20)
        inv.action_post()
    assert inv.amount_total==100000,inv.amount_total
    if not get('PAY'):
        bank=env['account.journal'].search([('type','=','bank'),('company_id','=',c.id)],limit=1)
        method=bank.inbound_payment_method_line_ids[:1]
        if not method.payment_account_id:method.payment_account_id=bank.default_account_id
        wizard=env['account.payment.register'].with_context(active_model='account.move',active_ids=inv.ids).create(dict(journal_id=bank.id,payment_method_line_id=method.id,amount=fin['invoice']['received_payment'],payment_date=inv.invoice_date))
        save('PAY',wizard._create_payments())
    assert inv.amount_residual==40000,inv.amount_residual
print('Seed complete',db)
