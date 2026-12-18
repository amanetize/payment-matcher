"""Tunable settings for the matcher. Tune on train seeds (1 to 3) only; see eval/splits.py."""

# Deduction rates for short-pay hypotheses, as fractions of the invoice amount.
# Indian TDS rates under the Income-tax Act 2025, s.393 (from 1 Apr 2026); same rates as the 1961 Act.
# 0.1% purchase of goods, 1% or 2% contractors, 2% commission or technical fees, 10% professional fees or rent.
# Checked against incometaxindia.gov.in on 2026-11-30.
# Known gap: real TDS is on the pre-GST value; here it is applied to the invoice amount as given.
DEDUCTION_RATES = [0.001, 0.01, 0.02, 0.10]
DEDUCTION_RATES_CONFIRMED = True

# Bank charges / rounding: payment may be short of the invoice total by up to this much (paise).
BANK_CHARGE_TOLERANCE_PAISE = 50_00  # 50 rupees, GUESS
# Rounding tolerance per invoice when a deduction is computed (paise).
ROUNDING_TOLERANCE_PAISE = 1_00

# Payer to customer resolution.
PAYER_CONFIDENT_SCORE = 0.85   # top customer score needed for auto
PAYER_CONFIDENT_MARGIN = 0.10  # gap to second customer needed for auto
PAYER_MIN_SCORE = 0.55         # below this a customer is not considered at all
PAYER_MAX_CUSTOMERS = 3        # customers tried in the lump-sum solver

# Stage 1 exact amount match: name score needed to accept a single-candidate match.
STAGE1_NAME_SCORE = 0.80

# Lump-sum solver bounds.
SOLVER_MAX_OPEN = 12
SOLVER_MAX_SUBSET = 6
HYPOTHESIS_MAX_SUBSET = 4

# Narration keywords that mark a credit as not an invoice payment.
NON_INVOICE_KEYWORDS = [
    "INT CR", "INTEREST", "INT.PD", "REFUND", "REVERSAL", "REV ", "CASH DEP",
    "CASHBACK", "DIVIDEND", "FD CLOSURE", "SWEEP",
]
# Word-bounded patterns from real statements (train accounts of the real-narration set, eval/splits.py):
# cash deposits written without a space, and card, AEPS, BBPS and micro-ATM settlements.
NON_INVOICE_PATTERNS = [
    r"^CASHDEP\b",
    r"(?<![A-Z])(?:VISA|MASTER|RUPAY|MAESTRO)\b.*\b(?:ACQ|SETTL|INT)(?![A-Z])",
    r"\bINTERCHANGE\b",
    r"\bACQ(?:DOM|SETT|UIRER)",
    r"\bMICRO ATM\b",
    r"^BBPS\b",
    r"^AEPS\b",
]

# Suffixes dropped from business names before fuzzy matching.
NAME_SUFFIXES = {
    "traders", "trader", "stores", "store", "pvt", "private", "ltd", "limited",
    "llp", "co", "and", "company", "enterprises", "enterprise", "the", "m", "s",
    "ms", "inc", "corp",
}

# ---- Payables guardian (engine/guardian.py). Tune on the demo set and train seeds 1 to 3 only. ----
# A bank account change newer than this is treated as unverified unless change_verified is yes.
ACCOUNT_CHANGE_WINDOW_DAYS = 90
# Same vendor and same amount within this many days, under a different invoice number: possible duplicate.
NEAR_DUPLICATE_DAYS = 10
# Several invoices on one PO within this many days, each under the sign-off limit but summing over it: split.
SPLIT_WINDOW_DAYS = 3
# Vendor name resolution in the payer agents (not used by the guardian to accept anything).
VENDOR_NAME_MATCH = 0.85
