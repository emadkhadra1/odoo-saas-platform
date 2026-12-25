assert env.cr.dbname=='MEP_TEST'
exec(open('seed.py').read())
prod=get('CBL-4X25')
src=wh.lot_stock_id
pick=env['stock.picking'].create(dict(origin='DEMO QA',picking_type_id=wh.int_type_id.id,location_id=src.id,location_dest_id=site.id,move_ids=[Command.create(dict(name=prod.name,product_id=prod.id,product_uom=prod.uom_id.id,product_uom_qty=100,location_id=src.id,location_dest_id=site.id))]))
pick.action_confirm()
pick.action_assign()
pick.move_ids.quantity=40
pick.move_ids.picked=True
action=pick.button_validate()
assert action['res_model']=='stock.backorder.confirmation'
env[action['res_model']].with_context(**action['context']).create({}).process()
assert pick.state=='done'
rest=env['stock.picking'].search([('backorder_id','=',pick.id)])
assert rest.move_ids.product_uom_qty==60
assert env['stock.quant']._get_available_quantity(prod,site)==40
print('Partial transfer 40, remaining 60 verified')
env.cr.rollback()
