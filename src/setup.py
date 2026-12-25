from pathlib import Path
assert env.cr.dbname=='LIVE_DEMO' and env.company.name=='My Company'
env.ref('base.user_admin').write(dict(login='presenter',password=Path('/private/presenter').read_text().strip()))
env['ir.config_parameter'].sudo().set_param('mep.isolated','yes')
env['ir.cron'].search([]).write({'active':False})
env['ir.mail_server'].search([]).write({'active':False})
env.ref('base.group_user').write({'implied_ids':[(4,env.ref(g).id) for g in ['project.group_project_milestone','stock.group_stock_multi_locations','uom.group_uom']]})
env.cr.commit()
