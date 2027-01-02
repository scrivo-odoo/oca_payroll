from odoo import fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain


class HrPayslipEmployees(models.TransientModel):
    _name = "hr.payslip.employees"
    _description = "Generate payslips for all selected employees"

    employee_ids = fields.Many2many(
        "hr.employee", "hr_employee_group_rel", "payslip_id", "employee_id", "Employees"
    )

    def compute_sheet(self):
        payslips = self.env["hr.payslip"]
        [data] = self.read()
        active_id = self.env.context.get("active_id")
        if active_id:
            [run_data] = (
                self.env["hr.payslip.run"]
                .browse(active_id)
                .read(["date_start", "date_end", "credit_note", "struct_id"])
            )
        from_date = run_data.get("date_start")
        to_date = run_data.get("date_end")
        struct_id = run_data.get("struct_id")
        if not data["employee_ids"]:
            raise UserError(
                self.env._("You must select employee(s) to generate payslip(s).")
            )
        employees = self.env["hr.employee"].browse(data["employee_ids"])
        # one payslip for each contract of the period in the company of the
        # payslip; a person without one still gets an empty payslip
        pairs = []
        for person in employees:
            contracts = person._get_contracts(
                date_start=from_date,
                date_end=to_date,
                domain=Domain("company_id", "=", person.company_id.id),
            )[person.id]
            pairs += [(person, contract_id) for contract_id in contracts.ids or [False]]
        for employee, contract_id in pairs:
            slip_data = (
                self.env["hr.payslip"]
                .with_context(contract=True)
                .get_payslip_vals(
                    from_date,
                    to_date,
                    employee.id,
                    contract_id=contract_id,
                    struct_id=struct_id,
                )
            )
            res = {
                "employee_id": employee.id,
                "name": slip_data["value"].get("name"),
                "struct_id": slip_data["value"].get("struct_id"),
                "contract_id": slip_data["value"].get("contract_id"),
                "payslip_run_id": active_id,
                "input_line_ids": [
                    (0, 0, x) for x in slip_data["value"].get("input_line_ids")
                ],
                "worked_days_line_ids": [
                    (0, 0, x) for x in slip_data["value"].get("worked_days_line_ids")
                ],
                "date_from": from_date,
                "date_to": to_date,
                "credit_note": run_data.get("credit_note"),
                "company_id": employee.company_id.id,
            }
            payslips += self.env["hr.payslip"].create(res)
        payslips._compute_name()
        payslips.compute_sheet()
        return {"type": "ir.actions.act_window_close"}
