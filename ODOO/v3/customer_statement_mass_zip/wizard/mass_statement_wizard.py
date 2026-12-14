import base64
import io
import re
import zipfile

from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class MassStatementWizard(models.TransientModel):
    _name = "mass.statement.wizard"
    _description = "Mass Customer Statement ZIP"

    statement_type = fields.Selection(
        selection=[
            ("activity", "Activity Statement"),
            ("detailed", "Detailed Activity Statement"),
            ("outstanding", "Outstanding Statement"),
        ],
        required=True,
        default="activity",
    )
    company_id = fields.Many2one(
        comodel_name="res.company",
        default=lambda self: self.env.company,
        string="Company",
        required=True,
    )
    date_end = fields.Date(required=True, default=fields.Date.context_today)
    date_start = fields.Date(required=True, default=lambda self: self._default_date_start())
    show_aging_buckets = fields.Boolean(default=True)
    show_only_overdue = fields.Boolean(
        help="Show only lines due before the selected date.",
    )
    filter_partners_non_due = fields.Boolean(
        string="Don't show partners with no due entries", default=True
    )
    filter_negative_balances = fields.Boolean(
        string="Exclude Negative Balances", default=True
    )
    aging_type = fields.Selection(
        [("days", "Age by Days"), ("months", "Age by Months")],
        string="Aging Method",
        default="days",
        required=True,
    )
    account_type = fields.Selection(
        [("asset_receivable", "Receivable"), ("liability_payable", "Payable")],
        default="asset_receivable",
        required=True,
    )
    excluded_accounts_selector = fields.Char(
        string="Accounts to exclude",
        help="Comma-separated list of account code expressions like 70%.",
    )
    show_balance = fields.Boolean(string="Show Balance column")
    zip_file = fields.Binary(string="ZIP file", readonly=True, attachment=False)
    zip_filename = fields.Char(string="ZIP filename", readonly=True)
    partner_count = fields.Integer(compute="_compute_partner_count")

    @api.model
    def _default_date_start(self):
        today = fields.Date.context_today(self)
        return (today.replace(day=1) - relativedelta(days=1)).replace(day=1)

    @api.depends_context("active_ids")
    def _compute_partner_count(self):
        count = len(self.env.context.get("active_ids", []))
        for wizard in self:
            wizard.partner_count = count

    @api.onchange("statement_type")
    def _onchange_statement_type(self):
        if self.statement_type == "detailed":
            self.show_aging_buckets = False
        elif self.statement_type in ("activity", "outstanding"):
            self.show_aging_buckets = True

    @api.onchange("aging_type")
    def _onchange_aging_type(self):
        today = fields.Date.context_today(self)
        if self.aging_type == "months":
            self.date_end = today.replace(day=1) - relativedelta(days=1)
            self.date_start = self.date_end.replace(day=1)
        else:
            self.date_end = today
            self.date_start = today - relativedelta(months=1)

    def _get_selected_partners(self):
        partners = self.env["res.partner"].browse(self.env.context.get("active_ids", [])).exists()
        if not partners:
            raise UserError(_("Select at least one customer."))
        return partners

    def _get_excluded_accounts_domain(self, selector):
        if not selector:
            return []
        domains = []
        for account_code in selector.split(","):
            account_code = account_code.strip()
            if not account_code:
                continue
            if "%" in account_code:
                domains.append([("code", "=like", account_code)])
            else:
                domains.append([("code", "=", account_code)])
        if not domains:
            return []
        if len(domains) == 1:
            return domains[0]
        from odoo.osv import expression

        return expression.OR(domains)

    def _get_excluded_accounts(self):
        domain = self._get_excluded_accounts_domain(self.excluded_accounts_selector)
        return self.env["account.account"].search(domain) if domain else self.env["account.account"]

    def _prepare_statement_data(self, partner):
        self.ensure_one()
        data = {
            "date_end": self.date_end,
            "company_id": self.company_id.id,
            "partner_ids": [partner.id],
            "show_aging_buckets": self.show_aging_buckets,
            "show_only_overdue": self.show_only_overdue,
            "filter_non_due_partners": False,
            "account_type": self.account_type,
            "aging_type": self.aging_type,
            "filter_negative_balances": False,
            "excluded_accounts_ids": self._get_excluded_accounts().ids,
        }
        if self.statement_type in ("activity", "detailed"):
            data.update({
                "date_start": self.date_start,
                "is_activity": True,
            })
        if self.statement_type == "detailed":
            data.update({
                "is_detailed": True,
                "show_balance": self.show_balance,
            })
        if self.statement_type == "outstanding":
            data.update({"is_outstanding": True})
        return data

    def _get_report_name(self, report_type):
        mapping = {
            ("activity", "qweb-pdf"): "partner_statement.activity_statement",
            ("activity", "xlsx"): "p_s.report_activity_statement_xlsx",
            ("detailed", "qweb-pdf"): "partner_statement.detailed_activity_statement",
            ("detailed", "xlsx"): "p_s.report_detailed_activity_statement_xlsx",
            ("outstanding", "qweb-pdf"): "partner_statement.outstanding_statement",
            ("outstanding", "xlsx"): "p_s.report_outstanding_statement_xlsx",
        }
        return mapping[(self.statement_type, report_type)]

    def _get_report_action(self, report_type):
        report_name = self._get_report_name(report_type)
        report = self.env["ir.actions.report"].search(
            [("report_name", "=", report_name), ("report_type", "=", report_type)],
            limit=1,
        )
        if not report:
            raise UserError(_("Report action not found: %s (%s)") % (report_name, report_type))
        return report

    def _render_report_content(self, report, partner, data, report_type):
        report_ref = report.report_name or report.report_file or report.name
        if report_type == "qweb-pdf":
            if not hasattr(report, "_render_qweb_pdf"):
                raise UserError(_("Your Odoo report engine does not expose _render_qweb_pdf."))
            try:
                content, _fmt = report._render_qweb_pdf(report_ref, partner.ids, data=data)
            except TypeError:
                try:
                    content, _fmt = report._render_qweb_pdf(partner.ids, data=data)
                except TypeError:
                    content, _fmt = report._render_qweb_pdf(report_ref, data=data)
            return content
        if report_type == "xlsx":
            if hasattr(report, "_render_xlsx"):
                try:
                    content, _fmt = report._render_xlsx(report_ref, partner.ids, data=data)
                except TypeError:
                    try:
                        content, _fmt = report._render_xlsx(partner.ids, data=data)
                    except TypeError:
                        content, _fmt = report._render_xlsx(report_ref, data=data)
                return content
            if hasattr(report, "render_xlsx"):
                try:
                    content, _fmt = report.render_xlsx(report_ref, partner.ids, data=data)
                except TypeError:
                    try:
                        content, _fmt = report.render_xlsx(partner.ids, data=data)
                    except TypeError:
                        content, _fmt = report.render_xlsx(report_ref, data=data)
                return content
            raise UserError(_("Your XLSX report engine does not expose _render_xlsx/render_xlsx."))
        raise UserError(_("Unsupported report type: %s") % report_type)

    def _sanitize_filename(self, value):
        value = re.sub(r"[\\/:*?\"<>|]+", "_", value or "")
        value = re.sub(r"\s+", "_", value).strip("._")
        return value or "partner"

    def _extension(self, report_type):
        return "pdf" if report_type == "qweb-pdf" else "xlsx"

    def _statement_label(self):
        labels = {
            "activity": "activity_statement",
            "detailed": "detailed_activity_statement",
            "outstanding": "outstanding_statement",
        }
        return labels[self.statement_type]

    def _entry_filename(self, partner, report_type):
        date_str = fields.Date.to_string(self.date_end).replace("-", "") if self.date_end else fields.Date.today().strftime("%Y%m%d")
        return "%s_%s_%s.%s" % (
            self._sanitize_filename(partner.display_name),
            self._statement_label(),
            date_str,
            self._extension(report_type),
        )

    def _zip_download_action(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_url",
            "url": "/web/content?model=%s&id=%s&field=zip_file&filename_field=zip_filename&download=true" % (self._name, self.id),
            "target": "self",
        }

    def _build_zip(self, report_type):
        self.ensure_one()
        partners = self._get_selected_partners()
        report = self._get_report_action(report_type)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for partner in partners:
                data = self._prepare_statement_data(partner)
                content = self._render_report_content(report, partner, data, report_type)
                zf.writestr(self._entry_filename(partner, report_type), content)
        buffer.seek(0)
        zip_name = "%s_%s.zip" % (self._statement_label(), fields.Date.to_string(self.date_end).replace("-", ""))
        self.write({
            "zip_file": base64.b64encode(buffer.getvalue()),
            "zip_filename": zip_name,
        })
        return self._zip_download_action()

    def action_zip_pdf(self):
        return self._build_zip("qweb-pdf")

    def action_zip_xlsx(self):
        return self._build_zip("xlsx")
