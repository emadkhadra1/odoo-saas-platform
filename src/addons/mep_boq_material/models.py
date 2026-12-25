from odoo import api,fields,models,Command
from odoo.exceptions import UserError

class Boq(models.Model):
    _name='mep.boq'
    _description='Material schedule'
    _check_company_auto=True
    name=fields.Char(required=True)
    project_id=fields.Many2one('project.project',required=True,check_company=True)
    company_id=fields.Many2one('res.company',default=lambda s:s.env.company,required=True)
    revision=fields.Integer(default=1)
    line_ids=fields.One2many('mep.boq.line','boq_id')
    approved=fields.Boolean(copy=False)
    total=fields.Float(compute='_sum')
    @api.depends('line_ids.amount')
    def _sum(self):
        for r in self:r.total=sum(r.line_ids.mapped('amount'))
    def write(self,v):
        if self.filtered('approved'):raise UserError('Approved revision is locked')
        return super().write(v)
    @api.ondelete(at_uninstall=False)
    def _locked(self):
        if self.filtered('approved'):raise UserError('Approved revision is locked')
    def action_approve(self):
        if not self.line_ids:raise UserError('Missing lines')
        self.write({'approved':True})

class Line(models.Model):
    _name='mep.boq.line'
    _description='Material item'
    _rec_name='product_id'
    boq_id=fields.Many2one('mep.boq',required=True,ondelete='cascade')
    product_id=fields.Many2one('product.product',required=True)
    qty=fields.Float(required=True)
    cost=fields.Float(required=True)
    amount=fields.Float(compute='_amount')
    _sql_constraints=[('positive','CHECK(qty>0 AND cost>=0)','Invalid quantity or cost')]
    @api.depends('cost','qty')
    def _amount(self):
        for r in self:r.amount=r.qty*r.cost
    @api.constrains('boq_id','product_id','qty','cost')
    def _check(self):
        if self.boq_id.filtered('approved'):raise UserError('Approved revision is locked')
    def write(self,v):
        self._check()
        return super().write(v)
    @api.ondelete(at_uninstall=False)
    def _locked(self):self._check()

class Request(models.Model):
    _name='mep.material.request'
    _description='Site materials'
    _check_company_auto=True
    name=fields.Char(required=True)
    company_id=fields.Many2one('res.company',default=lambda s:s.env.company,required=True)
    project_id=fields.Many2one('project.project',required=True,check_company=True)
    task_id=fields.Many2one('project.task',check_company=True)
    source_id=fields.Many2one('stock.location',required=True,check_company=True)
    site_id=fields.Many2one('stock.location',required=True,check_company=True)
    destination_id=fields.Many2one('stock.location',required=True,check_company=True)
    line_ids=fields.One2many('mep.material.line','request_id')
    state=fields.Selection([('draft','Draft'),('submitted','Submitted'),('approved','Approved')],default='draft',readonly=True,copy=False,required=True)
    transfer_id=fields.Many2one('stock.picking',copy=False,readonly=True)
    issue_id=fields.Many2one('stock.picking',copy=False,readonly=True)
    def write(self,v):
        if {'state','transfer_id','issue_id','create_uid'} & v.keys() or any(r.state!='draft' for r in self):raise UserError('Locked')
        return super().write(v)
    @api.model_create_multi
    def create(self,vals):
        for v in vals:v.update(state='draft',transfer_id=False,issue_id=False)
        return super().create(vals)
    def action_submit(self):
        self.ensure_one()
        if self.state!='draft' or not self.line_ids or self.source_id==self.site_id or self.source_id.usage!='internal' or self.site_id.usage!='internal' or self.destination_id.usage!='customer':raise UserError('Invalid request')
        for l in self.line_ids:
            if l.item_id.boq_id.project_id!=self.project_id or not l.item_id.boq_id.approved:raise UserError('Invalid BOQ')
        super().write({'state':'submitted'})
    def action_approve(self):
        self.ensure_one()
        if self.state!='submitted' or self.create_uid==self.env.user or not self.env.user.has_group('project.group_project_manager'):raise UserError('Separate project approval required')
        super().write({'state':'approved'})
    def action_transfer(self):return self._pick(False)
    def action_issue(self):return self._pick(True)
    def _pick(self,issue):
        self.ensure_one()
        self.check_access('write')
        if self.state!='approved' or not self.env.user.has_group('stock.group_stock_user'):raise UserError('Approval and stock rights required')
        self.env.cr.execute('SELECT id FROM mep_material_request WHERE id=%s FOR UPDATE',[self.id])
        self.invalidate_recordset()
        field='issue_id' if issue else 'transfer_id'
        pick=self[field]
        if not pick:
            src,dst=(self.site_id,self.destination_id) if issue else (self.source_id,self.site_id)
            if issue and self.transfer_id.state!='done':raise UserError('Validate transfer first')
            wh=self.source_id.warehouse_id
            op=wh.out_type_id if issue else wh.int_type_id
            moves=[]
            for l in self.line_ids:
                p=l.item_id.product_id
                if self.env['stock.quant']._get_available_quantity(p,src)<l.qty:raise UserError('Insufficient stock')
                moves.append(Command.create(dict(product_id=p.id,product_uom=p.uom_id.id,name=p.name,product_uom_qty=l.qty,location_id=src.id,location_dest_id=dst.id,mep_line_id=l.id)))
            pick=self.env['stock.picking'].create(dict(origin=self.name,picking_type_id=op.id,location_id=src.id,location_dest_id=dst.id,move_ids=moves))
            pick.action_confirm()
            pick.action_assign()
            super().write({field:pick.id})
        return dict(type='ir.actions.act_window',res_model='stock.picking',res_id=pick.id,views=[(False,'form')])

class Material(models.Model):
    _name='mep.material.line'
    _description='Requested quantity'
    request_id=fields.Many2one('mep.material.request',required=True,ondelete='cascade')
    item_id=fields.Many2one('mep.boq.line',required=True)
    qty=fields.Float(required=True)
    _sql_constraints=[('positive','CHECK(qty>0)','Positive quantities only')]
    _sql_constraints+=[('uniq','UNIQUE(request_id,item_id)','Duplicate item')]
    @api.constrains('request_id','item_id','qty')
    def _check(self):
        if any(r.state!='draft' for r in self.request_id):raise UserError('Locked')
    def write(self,v):
        self._check()
        return super().write(v)
    @api.ondelete(at_uninstall=False)
    def _locked(self):self._check()

class Move(models.Model):
    _inherit='stock.move'
    mep_line_id=fields.Many2one('mep.material.line')
