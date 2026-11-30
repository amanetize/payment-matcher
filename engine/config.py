"""Tunable settings for the matcher. Tune on dev seeds (1 to 3) only."""

# Deduction rates for short-pay hypotheses, as fractions of the invoice amount.
# GUESS, NOT CONFIRMED. These are common Indian TDS rates (0.1%, 1%, 2%, 10%).
# The plan says to confirm them from an official source before relying on them.
# Note: the Income Tax Act 2025 (in force from April 2026) renumbered TDS
# sections, so section-based tables from older guides may be out of date.
# Check https://www.incometaxindia.gov.in/w/tds-rates-1 before submission.
DEDUCTION_RATES = [0.001, 0.01, 0.02, 0.10]
DEDUCTION_RATES_CONFIRMED = False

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

# Suffixes dropped from business names before fuzzy matching.
NAME_SUFFIXES = {
    "traders", "trader", "stores", "store", "pvt", "private", "ltd", "limited",
    "llp", "co", "and", "company", "enterprises", "enterprise", "the", "m", "s",
    "ms", "inc", "corp",
}
