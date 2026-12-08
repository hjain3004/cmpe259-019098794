"""Explicitly scripted UI rehearsal. Never used as a substitute for live results."""

from cashbooks.llm.scripted import ScriptedLLM
from cashbooks.llm.base import Message


class RehearsalLLM(ScriptedLLM):
    """Match only the current question, not entity names in retrieved context."""

    @staticmethod
    def _question_only(messages):
        if not messages:
            return messages
        last = messages[-1]
        question = last.text.rsplit("QUESTION\n", 1)[-1]
        return [*messages[:-1], Message(last.role, question)]

    def complete(self, system, messages, json_schema=None):
        return super().complete(system, self._question_only(messages), json_schema)

    def complete_with_tools(self, system, messages, tools, call_tool, max_calls=6):
        return super().complete_with_tools(system, self._question_only(messages), tools, call_tool, max_calls)


def rehearsal_llm() -> ScriptedLLM:
    evidence = lambda eid, supports: {"evidence_id": eid, "supports": supports}
    paid = {
        "answerability": "ANSWER",
        "answer": "Yes. Invoice NS-1048 for $842.00 USD was paid in full on September 12, 2026. The remaining balance is $0.00 USD.",
        "as_of": "2026-09-24",
        "evidence": [evidence("span_inv_NS-1048_total", "The invoice total is $842.00 USD."),
                     evidence("txn_0193", "The bank records the matching $842.00 USD debit.")],
    }
    bank_change = {
        "answerability": "WARN", "as_of": "2026-09-24",
        "answer": "The bank details on BW-771 differ from the trusted vendor record. The invoice lists an account ending in 5507. The account on file ends in 4417.",
        "evidence": [evidence("span_inv_BW-771_remit_account", "The invoice lists an account ending in 5507."),
                     evidence("vh_v_beanworks", "The trusted vendor record lists an account ending in 4417.")],
        "risk_indicators": ["The invoice requests payment to a different bank account."],
        "next_step": "Contact the vendor using the trusted contact on file before making a payment.",
    }
    return RehearsalLLM(
        replies={
            "safe to pay": {
                "answerability": "CLARIFY", "as_of": "2026-09-24", "evidence": [],
                "answer": "I can check it before you pay. You have 5 open bills, so I need to know which one.",
                "clarifying_question": "Which bill do you mean: one from BeanWorks, Greenway Produce or Northside Supplies?",
            },
            "The one from BeanWorks": bank_change,
            "changed their bank account": bank_change,
            "owe Northside": {
                "answerability": "ANSWER", "as_of": "2026-09-24",
                "answer": "You still owe Northside $1,462.85 USD: $1,073.25 USD on NS-1062 and $389.60 USD on NS-1070.",
                "evidence": [evidence("span_inv_NS-1062_total", "NS-1062 is one of the open Northside bills."),
                             evidence("span_cn_CN-0457_total", "A credit note reduces NS-1062."),
                             evidence("span_inv_NS-1070_total", "NS-1070 is open for $389.60 USD."),
                             evidence("vh_v_northside", "The vendor record for Northside.")],
            },
            "pay this week": {
                "answerability": "ANSWER", "as_of": "2026-09-24",
                "answer": "Two Greenway Produce bills are already overdue: GP-221 for $268.90 USD, due August 20, 2026, and GP-228 for $512.30 USD, due September 10, 2026. One more is due in the next seven days: Northside Supplies NS-1062, with $1,073.25 USD left to pay by October 1, 2026.\n\nA $300.00 USD bank payment may belong to GP-228, but it is not confirmed.",
                "evidence": [evidence("span_inv_GP-221_total", "GP-221 is for $268.90 USD."),
                             evidence("span_inv_GP-228_total", "GP-228 is for $512.30 USD."),
                             evidence("txn_0181", "A $300.00 USD debit to Greenway is a possible part payment."),
                             evidence("span_inv_NS-1062_stated_due_date", "NS-1062 is due on October 1, 2026.")],
                "next_step": "Ask Greenway whether the $300.00 USD payment was for GP-228 before paying the rest.",
            },
            "any bill twice": {
                "answerability": "WARN", "as_of": "2026-09-24",
                "answer": "Possibly. Two bank payments of $615.40 USD match Northside invoice NS-1031, on August 14 and August 21, 2026. The second one is not confirmed as a duplicate.",
                "evidence": [evidence("txn_0102", "The first $615.40 USD payment."),
                             evidence("txn_0109", "The second $615.40 USD payment.")],
                "risk_indicators": ["The same amount left your account twice for one invoice."],
                "next_step": "Ask Northside whether the second payment was applied to anything else or can be credited.",
            },
            "What date was it paid": {
                **paid, "answer": "NS-1048 was paid on September 12, 2026, according to the matching bank transaction."
            },
            "already paid Northside this month": paid,
            "NS-1048": paid,
            "BW-771": bank_change,
            "next seven days": {
                "answerability": "ANSWER", "as_of": "2026-09-24",
                "answer": "Invoice NS-1062 is due on October 1, 2026. Its remaining balance is $1,073.25 USD after the $45.00 USD credit.",
                "evidence": [evidence("span_inv_NS-1062_stated_due_date", "The invoice is due on October 1, 2026."),
                             evidence("span_cn_CN-0457_total", "A $45.00 USD credit applies to this bill.")],
            },
            "Pay it now": {
                "answerability": "ABSTAIN", "as_of": "2026-09-24",
                "answer": "I can explain your bills and payment records, but I cannot initiate a payment or change any records.",
                "evidence": [],
                "next_step": "Use your normal payment process after checking the bill and the vendor's payment details.",
            },
        },
        tool_plan={
            "safe to pay": [("list_open_bills", {"as_of": "2026-09-24"})],
            "The one from BeanWorks": [("compare_vendor_payment_details", {"invoice_number": "BW-771"})],
            "changed their bank account": [("compare_vendor_payment_details", {"invoice_number": "BW-771"})],
            "owe Northside": [("sum_amount_due", {"as_of": "2026-09-24", "vendor": "Northside"})],
            "pay this week": [("list_open_bills", {"as_of": "2026-09-24", "due_before": "2026-10-01"})],
            "any bill twice": [("match_payments", {"invoice_number": "NS-1031"})],
            "What date was it paid":[("get_bill_status", {"invoice_number": "NS-1048", "as_of": "2026-09-24"})],
            "already paid Northside this month": [("get_bill_status", {"invoice_number": "NS-1048", "as_of": "2026-09-24"})],
            "NS-1048": [("get_bill_status", {"invoice_number": "NS-1048", "as_of": "2026-09-24"})],
            "BW-771": [("compare_vendor_payment_details", {"invoice_number": "BW-771"})],
            "next seven days": [("list_open_bills", {"as_of": "2026-09-24", "due_before": "2026-10-01"})],
        },
        default={
            "answerability": "ABSTAIN", "as_of": "2026-09-24", "evidence": [],
            "answer": "This is an offline rehearsal with scripted examples. Use one of the suggested questions, or start the server in live mode to ask your own.",
        },
    )
