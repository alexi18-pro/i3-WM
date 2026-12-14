# -*- coding: utf-8 -*-

from odoo import http, _
from odoo.http import request


class WebsiteProductVariantQuoteController(http.Controller):
    # -------------------------------------------------------------------------
    # GET: Página del formulario (solo aquí, no se pega al layout global)
    # -------------------------------------------------------------------------
    @http.route(
        ['/website/variant/quote/form'],
        type='http', auth='public', website=True, csrf=False, methods=['GET']
    )
    def website_variant_quote_form(self, **kwargs):
        """
        Renderiza la página propia del formulario de cotización.
        Usa query params para pasar product_template_id / product_variant_id / quantity.
        """
        return request.render(
            'odoo_website_product_variant_quote.website_variant_quote_form_page',
            {}
        )

    # -------------------------------------------------------------------------
    # POST: Procesa el formulario -> crea Oportunidad + SO + enlace
    # -------------------------------------------------------------------------
    @http.route(
        ['/website/variant/quote'],
        type='http', auth='public', website=True, csrf=True, methods=['POST']
    )
    def website_variant_quote(self, **post):
        """Crea Oportunidad (pipeline) + Cotización y las enlaza."""

        # ========= 1) CAMPOS DEL FORMULARIO =========
        # 1. Client Information
        full_name = (post.get('full_name') or '').strip()
        company = (post.get('company') or '').strip()
        position = (post.get('position') or '').strip()
        email = (post.get('email') or '').strip()
        phone = (post.get('phone') or '').strip()
        city = (post.get('city') or '').strip()

        # 2. Usage Profile
        usage_type = (post.get('usage_type') or '').strip()
        usage_other = (post.get('usage_other') or '').strip()
        change_frequency = (post.get('change_frequency') or '').strip()
        supplier = (post.get('supplier') or '').strip()

        # 3. Specific Needs
        lubricant_type = (post.get('lubricant_type') or '').strip()
        viscosity_known = (post.get('viscosity_known') or '').strip()
        viscosity_grade = (post.get('viscosity_grade') or '').strip()

        # 4. Technical & Logistic Support
        need_assistance = (post.get('need_assistance') or '').strip()
        delivery = (post.get('delivery') or '').strip()
        required_amount = (post.get('required_amount') or '').strip()
        electronic_invoice = (post.get('electronic_invoice') or '').strip()

        # 5. Estimated Budget and Urgency
        budget_range = (post.get('budget_range') or '').strip()
        delivery_date = (post.get('delivery_date') or '').strip()
        promotions = (post.get('promotions') or '').strip()

        # 6. Additional Comments
        comments = (post.get('comments') or '').strip()

        # Producto/cantidad (hidden en el form)
        qty = float(post.get('quantity') or 1.0)
        pt_id = int(post.get('product_template_id') or 0)
        pv_id = int(post.get('product_variant_id') or 0)

        # ========= 2) PARTNER =========
        partner = None
        if email:
            partner = request.env['res.partner'].sudo().search([('email', '=ilike', email)], limit=1)
        if not partner:
            partner = request.env['res.partner'].sudo().create({
                'name': full_name or email or _('Cliente Web'),
                'email': email or False,
                'phone': phone or False,
                'company_name': company or False,
                'city': city or False,
                'type': 'contact',
            })

        # ========= 3) TEXTO UNIFICADO (para SO.note y CRM.description) =========
        extra_info = _(
            "Position: %(position)s\n"
            "Usage: %(usage_type)s (%(usage_other)s)\n"
            "Change frequency: %(change_frequency)s\n"
            "Supplier: %(supplier)s\n"
            "Lubricant type: %(lubricant_type)s\n"
            "Viscosity known: %(viscosity_known)s %(viscosity_grade)s\n"
            "Need assistance: %(need_assistance)s\n"
            "Delivery: %(delivery)s\n"
            "Required amount: %(required_amount)s\n"
            "Electronic invoice: %(electronic_invoice)s\n"
            "Budget: %(budget_range)s\n"
            "Ideal delivery date: %(delivery_date)s\n"
            "Promotions: %(promotions)s\n"
            "Comments: %(comments)s"
        ) % {
            'position': position,
            'usage_type': usage_type,
            'usage_other': usage_other,
            'change_frequency': change_frequency,
            'supplier': supplier,
            'lubricant_type': lubricant_type,
            'viscosity_known': viscosity_known,
            'viscosity_grade': viscosity_grade,
            'need_assistance': need_assistance,
            'delivery': delivery,
            'required_amount': required_amount,
            'electronic_invoice': electronic_invoice,
            'budget_range': budget_range,
            'delivery_date': delivery_date,
            'promotions': promotions,
            'comments': comments,
        }

        # ========= 4) OBTENER PRODUCTOS =========
        # A) Directo del form (variant/template)
        product_variant = None
        if pv_id:
            product_variant = request.env['product.product'].sudo().browse(pv_id).exists()
        elif pt_id:
            pt = request.env['product.template'].sudo().browse(pt_id).exists()
            product_variant = pt.product_variant_id if pt else None

        # B) Si no hay producto en el form, usar carrito de cotización (quote.order en sesión)
        quote_items = []
        if not product_variant:
            qo_id = request.session.get('quote_order_id')
            if qo_id:
                qo = request.env['quote.order'].sudo().browse(qo_id).exists()
                if qo:
                    for l in qo.quote_lines:
                        if l.product_id:
                            quote_items.append((l.product_id, l.qty))

        # ========= 5) CREAR SALE ORDER =========
        sale_order = request.env['sale.order'].sudo().create({
            'partner_id': partner.id,
            'origin': 'Website Quote',
            'note': _(
                "Website quote request\n"
                "Client: %(client)s\nEmail: %(email)s\nPhone: %(phone)s\nCity/Region: %(city)s\n\n%(extra)s"
            ) % {'client': full_name or partner.name, 'email': email, 'phone': phone, 'city': city, 'extra': extra_info},
        })

        # Líneas SO: prioriza producto del form, sino usa carrito de cotización
        if product_variant:
            request.env['sale.order.line'].sudo().create({
                'order_id': sale_order.id,
                'product_id': product_variant.id,
                'name': product_variant.get_product_multiline_description_sale() or product_variant.display_name,
                'product_uom_qty': qty,
                'price_unit': product_variant.lst_price,
            })
        elif quote_items:
            for prod, q in quote_items:
                request.env['sale.order.line'].sudo().create({
                    'order_id': sale_order.id,
                    'product_id': prod.id,
                    'name': prod.get_product_multiline_description_sale() or prod.display_name,
                    'product_uom_qty': q or 1.0,
                    'price_unit': prod.lst_price,
                })
            # limpia el carrito de cotización
            try:
                request.env['quote.order'].sudo().browse(request.session.get('quote_order_id')).unlink()
                request.session['quote_order_id'] = False
            except Exception:
                pass
        # Si no hay producto ni carrito, la SO queda sin líneas (información va en note).

        # ========= 6) OPORTUNIDAD (PIPELINE) =========
        website = request.website
        team_id = website.salesteam_id.id if website.salesteam_id else False
        user_id = website.salesperson_id.id if website.salesperson_id else False

        tag = request.env['crm.tag'].sudo().search([('name', '=', 'Website')], limit=1)
        if not tag:
            tag = request.env['crm.tag'].sudo().create({'name': 'Website'})

        # Descripción con detalle de ítems (si existen)
        lines_desc = []
        for l in sale_order.order_line:
            lines_desc.append("- %s x %s" % (l.product_id.display_name, l.product_uom_qty))
        lines_txt = ("\n".join(lines_desc)) if lines_desc else _("(Sin líneas de producto)")

        opportunity = request.env['crm.lead'].sudo().create({
            'name': _("Cotización web: %s") % (full_name or partner.display_name),
            'type': 'opportunity',            # clave para que aparezca en Pipeline
            'partner_id': partner.id,
            'contact_name': full_name or False,
            'email_from': email or False,
            'phone': phone or False,
            'description': extra_info + "\n\n" + _("Items:\n%s") % lines_txt,
            'tag_ids': [(6, 0, [tag.id])],
            'team_id': team_id,
            'user_id': user_id,
            'company_id': sale_order.company_id.id,
        })

        # Enlazar SO -> oportunidad (campo provisto por sale_crm)
        try:
            sale_order.sudo().write({'opportunity_id': opportunity.id})
        except Exception:
            pass

        # (Opcional) mensajes en chatter
        try:
            sale_order.sudo().message_post(body=_("Oportunidad creada: %s") % opportunity.display_name, message_type='comment')
            opportunity.sudo().message_post(body=_("Cotización creada: %s") % sale_order.name, message_type='comment')
        except Exception:
            pass

        # ========= 7) REDIRECCIÓN OK =========
        return request.redirect('/contactus-thank-you')
