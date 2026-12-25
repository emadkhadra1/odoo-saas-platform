from math import isclose
def check(label,actual,expected):
    print(label,actual,expected,flush=True)
    assert isclose(actual,expected,abs_tol=.001) if isinstance(expected,(int,float)) else actual==expected,label
complete=db!='LIVE_DEMO'
for doc in [get('SO-MEP-001'),get('SO-CONSULT-001'),get('RFQ-B'),get('BILL-SUB-01')]+([get('INV-MEP-01'),get('PAY'),get('BILL-MAT-01')] if complete else []):check('currency '+doc._name,doc.currency_id.name,'LYD')
e=s['expected_reference']
check('contract',p.mep_sales,e['contract_value'])
check('budget',p.mep_budget,e['cost_budget'])
check('milestones',[round(get(m['key']).quantity_percentage*100) for m in a['milestones']],[20,30,40,10])
check('quotes',[get(q['key']).amount_total for q in s['rfqs']],[51500,50000,49000])
check('confirmed',[q['key'] for q in s['rfqs'] if get(q['key']).state=='purchase'],['RFQ-B'] if complete else [])
check('boq',boq.total,109000)
check('consult',get('SO-CONSULT-001').order_line.qty_to_invoice*150,1800)
check('consult unbilled',len(get('SO-CONSULT-001').invoice_ids),0)
check('hours',p.mep_hours,60)
check('labour',p.mep_labor,4000)
check('expense',p.mep_expenses,2200)
check('sub',p.mep_subcontract,12000)
for f,n in dict(materials=26800,commitment=50000,material_bill=50000,billed=100000,received=60000,due=40000).items():
    check(f,p['mep_'+f],n if complete else 0)
check('cost',p.mep_total,45000 if complete else 18200)
check('invoices',len(p.mep_contract.invoice_ids),int(complete))
for sku,qty in e['central_stock_after_transfer'].items():
    for loc,target in [(wh.lot_stock_id,qty if complete else 0),(site,0)]:
        check(sku+loc.name,env['stock.quant']._get_available_quantity(get(sku),loc,strict=True),target)
if complete:
    check('indicator',p.mep_indicator,55000)
    check('pct',p.mep_pct,e['budget_utilization_pct'])
    before=env['stock.picking'].search_count([])
    mr.action_transfer()
    mr.action_issue()
    check('pickings',env['stock.picking'].search_count([]),before)
for move in env['account.move'].search([('state','=','posted')]):
    check('balance '+move.name,sum(move.line_ids.mapped('balance')),0)
print('PASS',db)
