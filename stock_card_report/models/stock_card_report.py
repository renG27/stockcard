from odoo import models, fields, api, _

class StockCardReport(models.TransientModel):
    _name = 'stock.card.report'
    _description = 'Stock Card Report Line'
    _order = 'product_code asc'

    # --- Display Fields ---
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    product_code = fields.Char(related='product_id.default_code', string='Code')
    product_name = fields.Char(related='product_id.name', string='Name')
    uom_id = fields.Many2one('uom.uom', related='product_id.uom_id', string='UoM')
    
    # PERBAIKAN: Hapus 'related', jadikan field biasa agar tersimpan (stored)
    categ_id = fields.Many2one('product.category', string='Category', readonly=True)
    
    # --- Data Fields ---
    opening_stock = fields.Float(string='Original Stock', digits='Product Unit of Measure')
    
    # Flow Normal
    incoming_qty = fields.Float(string='Incoming (Beli/Prod)', digits='Product Unit of Measure')
    outgoing_qty = fields.Float(string='Outgoing (Jual)', digits='Product Unit of Measure')
    
    # Flow Koreksi (Opname/Scrap)
    adjustment_qty = fields.Float(string='Adjustment (Opname)', digits='Product Unit of Measure')
    
    # Rangkuman Pergerakan (Masuk - Keluar + Adj)
    net_change = fields.Float(string='Net Change', digits='Product Unit of Measure')
    
    final_stock = fields.Float(string='Final Stock', digits='Product Unit of Measure')
    
    # --- Technical Fields ---
    start_date = fields.Date()
    end_date = fields.Date()
    location_id = fields.Many2one('stock.location')

    def init_report(self, date_from, date_to, location_id, category_id=False):
        # 1. Ambil lokasi
        locations = self.env['stock.location'].search([('id', 'child_of', location_id)])
        loc_ids = tuple(locations.ids)
        
        # 2. Filter Category
        category_clause = ""
        cat_ids = ()
        if category_id:
            categories = self.env['product.category'].search([('id', 'child_of', category_id)])
            cat_ids = tuple(categories.ids)
            category_clause = " AND pt.categ_id IN %s "
        
        # 3. QUERY (UPDATE: Masukkan categ_id ke dalam INSERT)
        query = f"""
            INSERT INTO stock_card_report (
                product_id, categ_id, opening_stock, incoming_qty, outgoing_qty, adjustment_qty, 
                net_change, final_stock, 
                start_date, end_date, location_id, create_uid, create_date, write_uid, write_date
            )
            WITH 
            -- A. Moves Range
            moves_range AS (
                SELECT 
                    sm.product_id,
                    SUM(CASE WHEN sm.location_dest_id IN %s AND sm.location_id NOT IN %s AND ls.usage != 'inventory' THEN sm.product_qty ELSE 0 END) as in_qty,
                    SUM(CASE WHEN sm.location_id IN %s AND sm.location_dest_id NOT IN %s AND ld.usage != 'inventory' THEN sm.product_qty ELSE 0 END) as out_qty,
                    SUM(CASE 
                        WHEN sm.location_dest_id IN %s AND ls.usage = 'inventory' THEN sm.product_qty 
                        WHEN sm.location_id IN %s AND ld.usage = 'inventory' THEN -sm.product_qty 
                        ELSE 0 END) as adj_qty
                FROM stock_move sm
                JOIN stock_location ls ON sm.location_id = ls.id
                JOIN stock_location ld ON sm.location_dest_id = ld.id
                WHERE sm.state = 'done' AND sm.date::date BETWEEN %s AND %s
                GROUP BY sm.product_id
            ),
            -- B. Moves Future
            moves_future AS (
                SELECT sm.product_id,
                    SUM(CASE WHEN sm.location_dest_id IN %s AND sm.location_id NOT IN %s THEN sm.product_qty ELSE 0 END) 
                    -
                    SUM(CASE WHEN sm.location_id IN %s AND sm.location_dest_id NOT IN %s THEN sm.product_qty ELSE 0 END) 
                    as future_net_change
                FROM stock_move sm
                WHERE sm.state = 'done' AND sm.date::date > %s 
                GROUP BY sm.product_id
            ),
            -- C. Current Stock
            current_stock AS (
                SELECT product_id, SUM(quantity) as qty 
                FROM stock_quant WHERE location_id IN %s GROUP BY product_id
            )

            SELECT 
                pp.id,
                pt.categ_id, -- UPDATE: Ambil categ_id dari Product Template
                
                -- Opening
                (COALESCE(curr.qty, 0) - COALESCE(fut.future_net_change, 0)) - 
                (COALESCE(rng.in_qty, 0) - COALESCE(rng.out_qty, 0) + COALESCE(rng.adj_qty, 0)),
                
                COALESCE(rng.in_qty, 0),
                COALESCE(rng.out_qty, 0),
                COALESCE(rng.adj_qty, 0),
                
                -- Net Change
                (COALESCE(rng.in_qty, 0) - COALESCE(rng.out_qty, 0) + COALESCE(rng.adj_qty, 0)),
                
                -- Final
                COALESCE(curr.qty, 0) - COALESCE(fut.future_net_change, 0),
                
                %s, %s, %s, %s, NOW(), %s, NOW()
            
            FROM product_product pp
            JOIN product_template pt ON pp.product_tmpl_id = pt.id
            LEFT JOIN moves_range rng ON rng.product_id = pp.id
            LEFT JOIN moves_future fut ON fut.product_id = pp.id
            LEFT JOIN current_stock curr ON curr.product_id = pp.id
            WHERE 
                (COALESCE(curr.qty, 0) != 0 OR 
                 COALESCE(rng.in_qty, 0) != 0 OR 
                 COALESCE(rng.out_qty, 0) != 0 OR
                 COALESCE(rng.adj_qty, 0) != 0)
                 {category_clause}
        """
        
        params = [
            loc_ids, loc_ids, loc_ids, loc_ids, loc_ids, loc_ids, date_from, date_to, 
            loc_ids, loc_ids, loc_ids, loc_ids, date_to, 
            loc_ids, 
            date_from, date_to, location_id, self.env.uid, self.env.uid 
        ]
        
        if category_id:
            params.append(cat_ids)
        
        self.env.cr.execute(query, tuple(params))

    def action_view_details(self):
        self.ensure_one()
        return {
            'name': _(f'Details: {self.product_code}'),
            'type': 'ir.actions.act_window',
            'res_model': 'stock.move.line',
            'view_mode': 'tree,form',
            'domain': [
                ('product_id', '=', self.product_id.id),
                ('state', '=', 'done'),
                ('date', '>=', self.start_date),
                ('date', '<=', self.end_date),
                '|', ('location_id', 'child_of', self.location_id.id),
                     ('location_dest_id', 'child_of', self.location_id.id)
            ],
            'context': {'create': False, 'edit': False}
        }