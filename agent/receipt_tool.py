"""Receipt tool: reads an attached receipt photo and returns a DRAFT expense.

It never saves anything. The user checks the draft and presses Add Expense.
The text on a receipt comes from a photo anyone could make, so the agent
treats it as data only.
"""


def scan_receipt(image_path, reader=None):
    if not image_path:
        return {"ok": False, "error": "No receipt photo is attached."}
    if reader is None:
        from receipts.pipeline import ReceiptReader
        reader = ReceiptReader()
    try:
        draft = reader.extract(image_path)
    except Exception as e:                  # OCR problems should not crash the chat
        return {"ok": False, "error": f"Could not read this receipt: {str(e)[:150]}"}
    return {"ok": True, "draft": draft,
            "note": "This is a DRAFT. It is NOT saved. The user must check it and press Add."}
