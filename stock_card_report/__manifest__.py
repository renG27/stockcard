{
    'name': 'Stock Card Report (Fast SQL)',
    'version': '16.0.1.0.0',
    'category': 'Warehouse',
    'summary': 'Inventory Balance History with Opening/Closing',
    'author': 'DPS-2025',
    'depends': ['stock'],
    'data': [
        'security/ir.model.access.csv',
        'views/stock_card_views.xml',
    ],
    'installable': True,
    'application': False,
    'license': 'LGPL-3',
}