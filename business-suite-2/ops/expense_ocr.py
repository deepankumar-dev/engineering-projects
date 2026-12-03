"""#62 Expense management: receipt OCR + auto-categorisation. OCR needs
pytesseract + the Tesseract binary installed (`pip install pytesseract` plus
a system install of Tesseract) — imported lazily so the rest of this module
works even without it, e.g. when you already have the receipt text.
"""
from __future__ import annotations

import re

CATEGORY_KEYWORDS = {
    "Travel": ["uber", "ola", "taxi", "airline", "flight", "railway", "irctc"],
    "Food": ["restaurant", "cafe", "swiggy", "zomato", "food", "lunch", "dinner"],
    "Office Supplies": ["stationery", "printer", "paper", "office depot", "staples"],
    "Utilities": ["electricity", "water bill", "internet", "broadband", "mobile recharge"],
    "Software": ["subscription", "saas", "license", "aws", "azure", "software"],
}


def extract_text_from_receipt(image_path: str) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as e:
        raise ImportError("Install pytesseract + Pillow, and Tesseract OCR on your system, "
                           "to extract text from receipt images.") from e
    return pytesseract.image_to_string(Image.open(image_path))


def extract_amount(text: str) -> float | None:
    matches = re.findall(r"(?:rs\.?|inr|₹)\s?([\d,]+\.\d{2})", text, re.I)
    if not matches:
        matches = re.findall(r"total[:\s]*([\d,]+\.\d{2})", text, re.I)
    if not matches:
        return None
    return float(matches[-1].replace(",", ""))


def categorize_expense(text: str) -> str:
    lowered = text.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lowered for kw in keywords):
            return category
    return "Uncategorized"


def process_receipt_text(text: str) -> dict:
    return {"amount": extract_amount(text), "category": categorize_expense(text)}
