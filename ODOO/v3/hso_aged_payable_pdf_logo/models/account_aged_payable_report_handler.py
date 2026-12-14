# -*- coding: utf-8 -*-
# Part of HSO TECH. Adds company logo to the Aged Payable / Receivable PDF export only.

from odoo import models


class AccountAgedPayableReportHandler(models.AbstractModel):
    _inherit = "account.aged.payable.report.handler"

    def _custom_options_initializer(self, report, options, previous_options):
        super()._custom_options_initializer(report, options, previous_options=previous_options)

        # Flag to detect Aged Payable / Receivable in QWeb templates reliably.
        options["hso_is_aged_ap_ar_pdf"] = True

        # Keep the official PDF export extension hook (some versions may honor it).
        options.setdefault("custom_display_config", {})
        pdf_export = options["custom_display_config"].setdefault("pdf_export", {})
        pdf_export["company_information"] = "hso_aged_payable_pdf_logo.company_information_aged_payable"
