"""
PRISM — Data Synthesis Configuration
18 sectors, financial parameter distributions, stress arc probabilities.
"""

SECTORS = [
    {"code": "AUTO", "name": "Automotive & Parts",       "base_dscr": 1.35, "vol": 0.18, "stress_pct": 0.15},
    {"code": "METL", "name": "Metals & Mining",          "base_dscr": 1.25, "vol": 0.22, "stress_pct": 0.18},
    {"code": "CHEM", "name": "Chemicals",                "base_dscr": 1.40, "vol": 0.15, "stress_pct": 0.10},
    {"code": "FOOD", "name": "Food & Beverage",          "base_dscr": 1.55, "vol": 0.10, "stress_pct": 0.06},
    {"code": "AGRI", "name": "Agriculture",              "base_dscr": 1.30, "vol": 0.20, "stress_pct": 0.12},
    {"code": "PHRM", "name": "Pharmaceuticals",          "base_dscr": 1.60, "vol": 0.12, "stress_pct": 0.05},
    {"code": "TECH", "name": "Technology",               "base_dscr": 1.50, "vol": 0.16, "stress_pct": 0.08},
    {"code": "TELC", "name": "Telecommunications",       "base_dscr": 1.45, "vol": 0.11, "stress_pct": 0.07},
    {"code": "ENRG", "name": "Energy & Utilities",       "base_dscr": 1.35, "vol": 0.19, "stress_pct": 0.14},
    {"code": "REIT", "name": "Real Estate",              "base_dscr": 1.30, "vol": 0.17, "stress_pct": 0.16},
    {"code": "TRAN", "name": "Transportation & Logistics","base_dscr": 1.28, "vol": 0.18, "stress_pct": 0.13},
    {"code": "CONS", "name": "Construction & Engineering","base_dscr": 1.22, "vol": 0.21, "stress_pct": 0.17},
    {"code": "RETL", "name": "Retail & Consumer",        "base_dscr": 1.38, "vol": 0.16, "stress_pct": 0.11},
    {"code": "HLTH", "name": "Healthcare Services",      "base_dscr": 1.52, "vol": 0.13, "stress_pct": 0.06},
    {"code": "MDIA", "name": "Media & Entertainment",    "base_dscr": 1.32, "vol": 0.19, "stress_pct": 0.12},
    {"code": "INDU", "name": "Industrial Manufacturing", "base_dscr": 1.33, "vol": 0.17, "stress_pct": 0.13},
    {"code": "FINC", "name": "Financial Services",       "base_dscr": 1.48, "vol": 0.14, "stress_pct": 0.09},
    {"code": "DEFN", "name": "Defense & Aerospace",      "base_dscr": 1.55, "vol": 0.10, "stress_pct": 0.05},
]

SECTOR_MAP = {s["code"]: s for s in SECTORS}

STRESS_ARCS = ["stable", "recovery", "early_deterioration", "accelerated_stress"]

LOBS = ["CIB", "CCB", "AWM"]

LOAN_SIZE_PARAMS = {"mu": 4.8, "sigma": 1.1, "min_mm": 10, "max_mm": 2500}

FINANCIAL_DEFAULTS = {
    "tenor_range": (3, 10),
    "rate_range": (0.035, 0.085),
    "icr_base_range": (2.5, 8.0),
    "leverage_range": (1.5, 7.0),
    "margin_range": (0.06, 0.28),
    "oem_dep_range": (10, 75),
    "employee_range": (200, 25000),
    "lgd_range": (0.30, 0.60),
}

NEWS_CATEGORIES = [
    "earnings", "restructuring", "regulatory", "macro",
    "supply_chain", "commodity", "labor", "credit_event",
]

RAG_SECTIONS = [
    "risk_factors", "management_discussion", "financial_statements",
    "industry_overview", "outlook", "covenant_compliance",
]
