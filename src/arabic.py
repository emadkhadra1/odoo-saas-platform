assert env['ir.config_parameter'].sudo().get_param('mep.isolated')=='yes'
env['res.lang']._activate_lang('ar_001')
env['ir.module.module'].search([('state','=','installed')])._update_translations('ar_001')
env.ref('base.user_admin').lang='ar_001'
env.cr.commit()
