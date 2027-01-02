# Part of Odoo. See LICENSE file for full copyright and licensing details.

from dateutil.relativedelta import relativedelta

from odoo.fields import Date

from .common import TestPayslipBase


class TestPayslipBatchInputs(TestPayslipBase):
    def test_batch_payslip_lacks_the_inputs_of_its_structure(self):
        date_start = Date.today() + relativedelta(day=1)
        run = self.env["hr.payslip.run"].create(
            {
                "name": "Batch",
                "date_start": date_start,
                "date_end": date_start + relativedelta(months=1, days=-1),
            }
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [(4, self.richard_emp.id)]}
        )
        wizard.with_context(active_id=run.id).compute_sheet()
        self.assertEqual(
            run.slip_ids.input_line_ids.mapped("code"),
            ["SALEURO"],
        )

    def test_batch_for_another_company_lacks_the_inputs(self):
        company = self.env["res.company"].create({"name": "Second firm"})
        self.env.user.company_ids |= company
        self.developer_pay_structure.company_id = False
        employee = self.env["hr.employee"].create(
            {"name": "Of the second firm", "company_id": company.id}
        )
        date_start = Date.today() + relativedelta(day=1)
        employee.version_id.write(
            {
                "date_version": date_start,
                "contract_date_start": date_start,
                "wage": 1000.0,
                "struct_id": self.developer_pay_structure.id,
            }
        )
        values = self.Payslip.with_context(
            allowed_company_ids=[self.env.company.id, company.id]
        ).get_payslip_vals(
            date_start,
            date_start + relativedelta(months=1, days=-1),
            employee.id,
        )
        self.assertEqual(
            [line["code"] for line in values["value"]["input_line_ids"]],
            ["SALEURO"],
        )
