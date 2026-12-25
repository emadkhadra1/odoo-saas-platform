from odoo.exceptions import AccessError, UserError
for role,model,op in [('STORE','account.move','create'),('ACC','stock.move','write'),('ENG','hr.employee','write')]:
    assert not env[model].with_user(get('user_'+role)).has_access(op),(role,model)
    print('Denied',role,model,op)
eng=get('user_ENG')
try:
    get('ENG').with_user(eng).read(['hourly_cost'])
except AccessError:
    print('Cost restricted')
else:raise AssertionError('cost readable')
test=mr.with_user(eng).copy({'name':'NEGATIVE-TEST','line_ids':[Command.create(dict(item_id=mr.line_ids[0].item_id.id,qty=1))]})
test.action_submit()
try:test.action_approve()
except UserError:print('Self approval denied')
else:raise AssertionError('self approval')
env.cr.rollback()
