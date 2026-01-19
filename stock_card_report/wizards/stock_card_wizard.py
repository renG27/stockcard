from odoo import models, fields, _

class StockCardWizard(models.TransientModel):
    _name = 'stock.card.wizard'
    _description = 'Stock Card Report Wizard'

    date_from = fields.Date(string="Start Date", required=True, default=fields.Date.context_today)
    date_to = fields.Date(string="End Date", required=True, default=fields.Date.context_today)
    
    location_id = fields.Many2one('stock.location', string="Location", required=True, 
                                  domain=[('usage', 'in', ['internal', 'view'])])
    
    # NEW FIELD
    category_id = fields.Many2one('product.category', string="Product Category", 
                                  help="Leave empty to show all products")

    def button_generate(self):
        self.ensure_one()
        self.env['stock.card.report'].search([]).unlink()
        
        # Pass category_id.id to the init_report method
        self.env['stock.card.report'].init_report(
            self.date_from, 
            self.date_to, 
            self.location_id.id,
            self.category_id.id  # Pass Category Here
        )
        
        return {
            'name': _(f'Stock Card: {self.date_from} to {self.date_to}'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.card.report',
            'view_mode': 'tree',
            'target': 'current',
        }