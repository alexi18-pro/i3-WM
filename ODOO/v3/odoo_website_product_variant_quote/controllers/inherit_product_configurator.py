from odoo.http import request, route
from odoo.addons.website_sale.controllers.variant import WebsiteSaleVariantController

class ProductConfiguratorVisibility(WebsiteSaleVariantController):

    @route('/website_sale/get_combination_info', type='json', auth='public', methods=['POST'], website=True)
    def get_combination_info_website(self, product_template_id, product_id, combination, add_qty, parent_combination=None, **kwargs):
        res = super().get_combination_info_website(product_template_id, product_id, combination, add_qty, parent_combination=parent_combination, **kwargs)
        if res and res.get('product_id'):
            res['quote_variant'] = True
            visible_product = request.env['product.product'].sudo().browse(res['product_id'])
            if visible_product and visible_product.quote_products:
                res['quote_variant'] = False
        return res