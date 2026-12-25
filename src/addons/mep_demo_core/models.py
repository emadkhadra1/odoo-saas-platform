from odoo import fields,models
class Project(models.Model):
    _inherit='project.project'
    mep_code=fields.Char(index=True)
    mep_site=fields.Char()
    mep_scope=fields.Text()
    mep_contract=fields.Many2one('sale.order',check_company=True)
    mep_budget=fields.Monetary(currency_field='currency_id')
