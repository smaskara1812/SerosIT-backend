"""Where an applicant is on the way to becoming an employee, and the one thing to do next.

The new-joiner process runs over four pages (Applicants, Offer Letter, Print Offer Letter, Employee). This works out the step an applicant is on from the
data, so each page can show the same strip: which steps are done, which is current, and a single "next" button that opens the right page.
"""

STEPS = [
    ("applicant", "Applicant"),
    ("letter", "Offer letter"),
    ("approval", "Approval"),
    ("sent", "Send to applicant"),
    ("accepted", "Accepted"),
    ("employee", "Employee"),
]
SENT = ("S", "R")
BASE = "/rig-personnel"


def journey_for(appl):
    """{steps: [{key, label, state done|current|todo}], stage, message, next: {label, to, right} | None, ended: bool}"""
    letter = getattr(appl, "offer_letter", None)
    pk = appl.pk
    nxt, ended = None, False

    if appl.fs_emp_id or appl.fs_new_appl_status == "J":
        current, message = 6, "This applicant is now an employee."
        nxt = {"label": "Open the employee record", "to": f"{BASE}/fs-employee/{appl.fs_emp_id}", "right": "hr.fs_employee"} if appl.fs_emp_id else None
    elif appl.fs_new_appl_status in ("R", "C") or (letter and letter.response_status in ("D", "C")):
        word = "declined" if (letter and letter.response_status == "D") or appl.fs_new_appl_status == "R" else "closed"
        current, message, ended = 5, f"The offer was {word}. Nothing more to do for this applicant.", True
    elif letter is None:
        current, message = 2, "The applicant is saved. Next, create the offer letter."
        nxt = {"label": "Create the offer letter", "to": f"{BASE}/offer-letters/new?applicant={pk}", "right": "hr.fs_offer_letters", "need": "add"}
    elif letter.cr_status != "F":
        sent_back = letter.cr_status == "N"  # same meaning as workflow_state() in views/offer_letters.py
        current = 2
        message = "The offer letter was sent back. Make the changes, then press Finalise." if sent_back else "Fill in the offer letter, then press Finalise to send it for approval."
        nxt = {"label": "Open the offer letter", "to": f"{BASE}/offer-letters/{pk}/edit", "right": "hr.fs_offer_letters"}
    elif letter.l1_approval_status == "R":
        current, message = 3, "The approver rejected the offer letter. Open it, change it and finalise again."
        nxt = {"label": "Open the offer letter", "to": f"{BASE}/offer-letters/{pk}/edit", "right": "hr.fs_offer_letters"}
    elif letter.l1_approval_status != "A":
        current, message = 3, "The offer letter is waiting for the approver. Nothing for you to do until it is approved."
        nxt = {"label": "Open the offer letter", "to": f"{BASE}/offer-letters/{pk}/edit", "right": "hr.fs_offer_letters"}
    elif letter.response_status == "A":  # accepted, whether through the link or on paper
        current, message = 6, "The applicant accepted. Next, make them an employee."
        nxt = {"label": "Make employee", "to": f"{BASE}/employees/{pk}", "right": "hr.fs_employees", "need": "add"}
    elif letter.offer_letter_status not in SENT:
        current, message = 4, "The offer letter is approved. Next, print it or mail it to the applicant."
        nxt = {"label": "Print / send the offer letter", "to": f"{BASE}/print-offer-letters/{pk}", "right": "hr.fs_offer_letter_print"}
    else:
        current, message = 5, "The offer letter has been sent. Waiting for the applicant to accept from the link in the mail. If they accepted on paper, mark it accepted on the offer letter."
        nxt = {"label": "Open the offer letter", "to": f"{BASE}/offer-letters/{pk}/edit", "right": "hr.fs_offer_letters"}


    # Each step's pill opens that step's page for this person, when there is something to open.
    joined = bool(appl.fs_emp_id or appl.fs_new_appl_status == "J")
    links = {
        "applicant": (f"{BASE}/applicants/{pk}/edit", "hr.fs_applicants"),
        "letter": (f"{BASE}/offer-letters/{pk}/edit", "hr.fs_offer_letters") if letter else None,
        "approval": (f"{BASE}/offer-letters/{pk}/edit", "hr.fs_offer_letters") if letter else None,
        "sent": (f"{BASE}/print-offer-letters/{pk}", "hr.fs_offer_letter_print") if letter and letter.cr_status == "F" and letter.l1_approval_status == "A" else None,
        "accepted": (f"{BASE}/offer-letters/{pk}/edit", "hr.fs_offer_letters") if letter and letter.response_status == "A" else None,
        "employee": (f"{BASE}/fs-employee/{appl.fs_emp_id}", "hr.fs_employee") if joined and appl.fs_emp_id
        else ((f"{BASE}/employees/{pk}", "hr.fs_employees") if letter and letter.response_status == "A" else None),
    }
    steps = []
    for i, (key, label) in enumerate(STEPS, start=1):
        done = i < current or (current == 6 and (appl.fs_emp_id or appl.fs_new_appl_status == "J"))
        to, right = links[key] or (None, None)
        steps.append({"key": key, "label": label, "state": "done" if done else ("current" if i == current and not ended else "todo"), "to": to, "right": right})
    return {"steps": steps, "stage": current, "message": message, "next": nxt, "ended": ended}
