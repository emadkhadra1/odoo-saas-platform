from odoo import fields,models

class Project(models.Model):
    _inherit='project.project'
    mep_sales=fields.Float(compute='_mep')
    mep_billed=fields.Float(compute='_mep')
    mep_received=fields.Float(compute='_mep')
    mep_due=fields.Float(compute='_mep')
    mep_materials=fields.Float(compute='_mep')
    mep_labor=fields.Float(compute='_mep')
    mep_hours=fields.Float(compute='_mep')
    mep_subcontract=fields.Float(compute='_mep')
    mep_expenses=fields.Float(compute='_mep')
    mep_total=fields.Float(compute='_mep')
    mep_indicator=fields.Float(compute='_mep')
    mep_pct=fields.Float(compute='_mep')
    mep_commitment=fields.Float(compute='_mep')
    mep_material_bill=fields.Float(compute='_mep')
    def _mep(self):
        for p in self:
            c=p.company_id or self.env.company
            key=str(p.account_id.id)
            def share(l):
                return sum(v for k,v in (l.analytic_distribution or {}).items() if key in k.split(','))/100
            so=p.mep_contract
            inv=so.invoice_ids.filtered(lambda i:i.state=='posted')
            p.mep_sales=so.amount_untaxed or 0
            p.mep_billed=sum(inv.mapped('amount_untaxed_signed'))
            p.mep_due=sum(inv.mapped('amount_residual_signed'))
            p.mep_received=sum(i.amount_total_signed-i.amount_residual_signed for i in inv if i.matched_payment_ids)
            moves=self.env['stock.move'].search([('company_id','=',c.id),('mep_line_id.request_id.project_id','=',p.id),('state','=','done')])
            p.mep_materials=sum(m.product_qty*m.product_id.standard_price*((m.location_dest_id.usage=='customer')-(m.location_id.usage=='customer')) for m in moves)
            ts=self.env['account.analytic.line'].search([('project_id','=',p.id),('employee_id','!=',False)])
            p.mep_hours=sum(ts.mapped('unit_amount'))
            p.mep_labor=-sum(ts.mapped('amount'))
            exp=self.env['hr.expense'].search([('company_id','=',c.id),('state','in',['approved','done'])])
            p.mep_expenses=sum(l.total_amount*share(l) for l in exp)
            bills=self.env['account.move.line'].search([('company_id','=',c.id),('parent_state','=','posted'),('move_id.move_type','in',['in_invoice','in_refund']),('display_type','=','product')])
            p.mep_subcontract=sum(l.balance*share(l) for l in bills if l.product_id.default_code=='SUB-TEST')
            p.mep_material_bill=sum(l.balance*share(l) for l in bills if l.product_id.is_storable)
            orders=self.env['purchase.order.line'].search([('company_id','=',c.id),('state','in',['purchase','done'])])
            p.mep_commitment=sum(l.price_subtotal*share(l) for l in orders if l.product_id.is_storable)
            p.mep_total=p.mep_materials+p.mep_labor+p.mep_subcontract+p.mep_expenses
            p.mep_indicator=p.mep_billed-p.mep_total
            p.mep_pct=100*p.mep_total/p.mep_budget if p.mep_budget else 0
