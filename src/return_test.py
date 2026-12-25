assert env.cr.dbname=='MEP_TEST'
exec(open('seed.py').read())
wiz=env['stock.return.picking'].with_context(active_model='stock.picking',active_id=mr.issue_id.id,active_ids=mr.issue_id.ids).create({})
out=wiz.action_create_returns_all()
finish(env['stock.picking'].browse(out['res_id']))
env.invalidate_all()
print('Materials after return',p.mep_materials)
assert p.mep_materials==0
env.cr.rollback()
