# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.fields import Date
from odoo.tests import Form

from .common import TestPayslipBase

FIRST_START = "2026-01-01"
SECOND_START = "2026-09-16"


class TestPayslipEveryContract(TestPayslipBase):
    """A person may have two contracts in one month: ended and taken again.

    A test is named after the wrong behaviour it catches.
    """

    def _worker(self, name, **values):
        employee = self.env["hr.employee"].create({"name": name})
        employee.version_id.write(
            {
                "date_version": FIRST_START,
                "contract_date_start": FIRST_START,
                "wage": 1000.0,
                "struct_id": self.developer_pay_structure.id,
                **values,
            }
        )
        if "journal_id" in self.Contract._fields:
            employee.version_id.journal_id = self.richard_contract.journal_id
        return employee

    def _rehired(self):
        employee = self._worker("Rehired", contract_date_end="2026-09-15")
        employee.create_version(
            {
                "date_version": SECOND_START,
                "contract_date_start": SECOND_START,
                "contract_date_end": False,
            }
        )
        return employee

    def _batch(self, employees):
        run = self.env["hr.payslip.run"].create(
            {"name": "September", "date_start": "2026-09-01", "date_end": "2026-09-30"}
        )
        wizard = self.env["hr.payslip.employees"].create(
            {"employee_ids": [(6, 0, employees.ids)]}
        )
        wizard.with_context(active_id=run.id).compute_sheet()
        return run.slip_ids

    def _contracts_paid(self, slips):
        return sorted(str(slip.contract_id.contract_date_start) for slip in slips)

    def test_batch_pays_only_the_first_contract_of_the_month(self):
        slips = self._batch(self._rehired())
        self.assertEqual(self._contracts_paid(slips), [FIRST_START, SECOND_START])

    def test_batch_makes_two_payslips_of_a_contract_raised_inside_the_month(self):
        employee = self._worker("Raised")
        employee.create_version({"date_version": SECOND_START, "wage": 1200.0})
        slips = self._batch(employee)
        self.assertEqual(self._contracts_paid(slips), [FIRST_START])

    def test_batch_loses_the_person_without_a_contract_in_the_month(self):
        employee = self.env["hr.employee"].create({"name": "No contract"})
        self.assertEqual(self._batch(employee).employee_id, employee)

    def test_form_keeps_the_contract_of_the_previous_employee(self):
        first, second = self._worker("First"), self._worker("Second")
        form = Form(
            self.Payslip.with_context(
                default_date_from="2026-09-01", default_date_to="2026-09-30"
            )
        )
        form.employee_id = first
        form.employee_id = second
        self.assertEqual(form.contract_id, second.version_id)

    def test_form_keeps_the_structure_of_the_previous_employee(self):
        first = self._worker("First")
        second = self._worker("Second", struct_id=self.sales_pay_structure.id)
        form = Form(
            self.Payslip.with_context(
                default_date_from="2026-09-01", default_date_to="2026-09-30"
            )
        )
        form.employee_id = first
        form.employee_id = second
        self.assertEqual(form.struct_id, self.sales_pay_structure)

    def _form(self):
        return Form(
            self.Payslip.with_context(
                default_date_from="2026-09-01", default_date_to="2026-09-30"
            )
        )

    def test_form_keeps_the_lines_of_the_previous_employee_without_a_contract(self):
        first = self._worker("First")
        second = self.env["hr.employee"].create({"name": "No contract"})
        slip = self.Payslip.create(
            {
                "employee_id": first.id,
                "contract_id": first.version_id.id,
                "struct_id": self.developer_pay_structure.id,
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
                **(
                    {"journal_id": first.version_id.journal_id.id}
                    if "journal_id" in self.Payslip._fields
                    else {}
                ),
            }
        )
        slip.onchange_dates()
        slip.onchange_struct_id()
        slip.compute_sheet()
        slip.action_payslip_draft()
        form = Form(slip)
        form.employee_id = second
        self.assertEqual(
            (
                len(form.dynamic_filtered_payslip_lines),
                len(form.worked_days_line_ids),
                len(form.input_line_ids),
                "No contract" in form.name,
                bool(form.contract_id),
                bool(form.struct_id),
            ),
            (0, 0, 0, True, False, False),
        )

    def test_form_drops_the_structure_of_a_payslip_of_the_same_employee(self):
        employee = self._worker("First")
        slip = self.Payslip.create(
            {
                "employee_id": employee.id,
                "contract_id": employee.version_id.id,
                "struct_id": self.sales_pay_structure.id,
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
                **(
                    {"journal_id": employee.version_id.journal_id.id}
                    if "journal_id" in self.Payslip._fields
                    else {}
                ),
            }
        )
        form = Form(slip)
        form.date_from = "2026-09-02"
        self.assertEqual(form.struct_id, self.sales_pay_structure)

    def test_batch_counts_the_days_after_the_end_of_a_contract(self):
        """September 2026 has 11 working days in each half."""
        slips = self._batch(self._rehired()).sorted(
            lambda slip: slip.contract_id.contract_date_start
        )
        days = [
            sum(
                slip.worked_days_line_ids.filtered(
                    lambda line: line.code == "WORK100"
                ).mapped("number_of_days")
            )
            for slip in slips
        ]
        self.assertEqual(days, [11, 11])

    def test_form_saves_the_lines_of_the_previous_employee(self):
        first = self._worker("First")
        second = self._worker("Second")
        slip = self.Payslip.create(
            {
                "employee_id": first.id,
                "contract_id": first.version_id.id,
                "struct_id": self.developer_pay_structure.id,
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
                **(
                    {"journal_id": first.version_id.journal_id.id}
                    if "journal_id" in self.Payslip._fields
                    else {}
                ),
            }
        )
        slip.onchange_dates()
        slip.onchange_struct_id()
        slip.compute_sheet()
        slip.action_payslip_draft()
        form = Form(slip)
        form.employee_id = second
        form.save()
        self.assertFalse(slip.line_ids)

    def _moved(self, version):
        """Give a contract version to another company."""
        version.company_id = self.env["res.company"].create({"name": "Other firm"})
        return version

    def _computed(self, employee, **values):
        slip = self.Payslip.create(
            {
                "employee_id": employee.id,
                "struct_id": self.developer_pay_structure.id,
                "date_from": "2026-09-01",
                "date_to": "2026-09-30",
                **(
                    {"journal_id": self.richard_contract.journal_id.id}
                    if "journal_id" in self.Payslip._fields
                    else {}
                ),
                **values,
            }
        )
        slip.compute_sheet()
        slip.action_payslip_draft()
        return slip

    def test_batch_pays_a_contract_of_another_company(self):
        employee = self._rehired()
        self._moved(employee.version_ids.sorted("date_version")[1])
        slips = self._batch(employee)
        self.assertEqual(self._contracts_paid(slips), [FIRST_START])

    def test_batch_pays_a_person_by_the_contract_of_another_company_alone(self):
        employee = self._worker("Elsewhere")
        self._moved(employee.version_id)
        slip = self._batch(employee)
        self.assertEqual(
            (len(slip), bool(slip.contract_id), len(slip.line_ids)), (1, False, 0)
        )

    def test_form_takes_the_contract_of_another_company(self):
        employee = self._worker("Elsewhere")
        self._moved(employee.version_id)
        form = self._form()
        form.employee_id = employee
        self.assertFalse(form.contract_id)

    def test_form_keeps_the_lines_of_a_payslip_that_had_no_contract(self):
        slip = self._computed(self._worker("First"))
        self.assertTrue(slip.line_ids)
        form = Form(slip)
        form.employee_id = self._worker("Second")
        form.save()
        self.assertFalse(slip.line_ids)

    def test_form_drops_the_new_employee_when_a_date_moves(self):
        first, second = self._worker("First"), self._worker("Second")
        form = self._form()
        form.employee_id = first
        form.employee_id = second
        with form.input_line_ids.edit(0) as line:
            line.amount = 5.0
        form.date_from = "2026-09-02"
        self.assertEqual(
            (form.contract_id, form.struct_id),
            (second.version_id, self.developer_pay_structure),
        )

    def test_form_keeps_a_contract_of_another_company_on_a_draft(self):
        employee = self._worker("Elsewhere")
        slip = self._computed(employee, contract_id=employee.version_id.id)
        self._moved(employee.version_id)
        form = Form(slip)
        form.date_from = "2026-09-02"
        self.assertFalse(form.contract_id)

    def test_raise_on_the_last_weekend_leaves_the_month_without_working_time(self):
        employee = self._worker("Raised late")
        employee.create_version({"date_version": "2026-05-30", "wage": 1300.0})
        lines = self.Payslip.get_worked_day_lines(
            employee.version_id, Date.to_date("2026-05-01"), Date.to_date("2026-05-31")
        )
        self.assertEqual(
            [line["number_of_days"] for line in lines if line["code"] == "WORK100"],
            [21.0],
        )
