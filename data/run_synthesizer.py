import os
import sys
import json
import random
import numpy as np
from pathlib import Path
from faker import Faker
import scipy.stats as stats

# Ensure data directory is in path
sys.path.insert(0, str(Path(__file__).parent))
from config import (
    SECTORS, SECTOR_MAP, LOBS, LOAN_SIZE_PARAMS,
    FINANCIAL_DEFAULTS, NEWS_CATEGORIES, RAG_SECTIONS
)

def run_synthesis(num_borrowers=500, output_dir=None):
    if output_dir is None:
        output_dir = Path(__file__).parent / "output"
    else:
        output_dir = Path(output_dir)
    
    output_dir.mkdir(parents=True, exist_ok=True)
    
    fake = Faker()
    Faker.seed(42)
    random.seed(42)
    np.random.seed(42)
    
    print(f"Synthesizing {num_borrowers} borrowers...")
    
    # 1. Generate Borrower Profiles
    borrowers = []
    
    # Pre-generate borrower IDs for supply chain linkages
    borrower_ids = [f"BRWR_{i:06d}" for i in range(1, num_borrowers + 1)]
    
    for i, bid in enumerate(borrower_ids):
        sector = random.choice(SECTORS)
        
        # Lognormal loan size
        mu = LOAN_SIZE_PARAMS["mu"]
        sigma = LOAN_SIZE_PARAMS["sigma"]
        loan_size = np.random.lognormal(mean=mu, sigma=sigma)
        loan_size = float(np.clip(loan_size, LOAN_SIZE_PARAMS["min_mm"], LOAN_SIZE_PARAMS["max_mm"]))
        
        tenor = random.randint(*FINANCIAL_DEFAULTS["tenor_range"])
        rate = float(random.uniform(*FINANCIAL_DEFAULTS["rate_range"]))
        lob = random.choice(LOBS)
        employee_count = random.randint(*FINANCIAL_DEFAULTS["employee_range"])
        oem_dep = float(random.uniform(*FINANCIAL_DEFAULTS["oem_dep_range"]))
        lgd = float(random.uniform(*FINANCIAL_DEFAULTS["lgd_range"]))
        city = fake.city()
        company_name = fake.company()
        
        # Decide stress arc
        # Highly stressed sectors get higher probability of deterioration/stress
        stress_prob = sector["stress_pct"]
        rand_val = random.random()
        if rand_val < stress_prob * 0.4:
            stress_arc = "accelerated_stress"
        elif rand_val < stress_prob:
            stress_arc = "early_deterioration"
        elif rand_val < stress_prob + 0.15:
            stress_arc = "recovery"
        else:
            stress_arc = "stable"
            
        # Financials Trajectory (8 Quarters)
        quarters = ["2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4", "2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4"]
        financials = []
        
        base_dscr = sector["base_dscr"]
        vol = sector["vol"]
        
        # Start DSCR
        if stress_arc == "stable":
            dscr = float(random.uniform(base_dscr - 0.1, base_dscr + 0.3))
        elif stress_arc == "recovery":
            dscr = float(random.uniform(0.60, 0.74))
        elif stress_arc == "early_deterioration":
            dscr = float(random.uniform(1.05, 1.25))
        else: # accelerated_stress
            dscr = float(random.uniform(0.85, 1.05))
            
        revenue = loan_size * random.uniform(1.5, 3.5)
        
        for q_idx, q in enumerate(quarters):
            if stress_arc == "stable":
                dscr += random.uniform(-vol * 0.4, vol * 0.4)
            elif stress_arc == "recovery":
                dscr += random.uniform(-0.01, 0.08)
            elif stress_arc == "early_deterioration":
                dscr -= random.uniform(0.02, 0.07)
            else: # accelerated_stress
                dscr -= random.uniform(0.05, 0.14)
                
            dscr = float(max(0.2, dscr))
            icr = float(max(0.5, dscr * random.uniform(2.2, 3.5)))
            leverage = float(max(0.8, 8.5 - dscr * 4.0 + random.uniform(-0.3, 0.3)))
            
            # EBITDA margin
            ebitda_margin = float(random.uniform(*FINANCIAL_DEFAULTS["margin_range"]))
            revenue_growth = float(random.uniform(-0.08, 0.18) if stress_arc == "stable" else random.uniform(-0.25, 0.05))
            revenue *= (1 + revenue_growth / 4)
            
            financials.append({
                "quarter": q,
                "dscr": round(dscr, 3),
                "icr": round(icr, 3),
                "leverage_ratio": round(leverage, 3),
                "revenue_mm": round(revenue, 2),
                "ebitda_margin": round(ebitda_margin, 3),
                "revenue_growth_yoy": round(revenue_growth, 3)
            })
            
        current_dscr = financials[-1]["dscr"]
        current_icr = financials[-1]["icr"]
        current_leverage = financials[-1]["leverage_ratio"]
        
        # Calculate Credit Score (0-100)
        # Factor scoring model matching the skills.py credit scoring
        score_base = 50.0
        score_base += (current_dscr - 0.75) * 25
        score_base += (5.0 - current_leverage) * 8
        score_base += (current_icr - 2.0) * 3
        if stress_arc == "stable": score_base += 15
        elif stress_arc == "recovery": score_base += 5
        elif stress_arc == "early_deterioration": score_base -= 10
        elif stress_arc == "accelerated_stress": score_base -= 25
        
        credit_score = float(np.clip(score_base, 10.0, 99.0))
        
        rating = "AAA" if credit_score >= 90 else "AA" if credit_score >= 80 else "A" if credit_score >= 70 else "BBB" if credit_score >= 60 else "BB" if credit_score >= 48 else "B" if credit_score >= 32 else "CCC"
        pd_estimate = float({"AAA":0.001,"AA":0.002,"A":0.005,"BBB":0.012,"BB":0.030,"B":0.080,"CCC":0.200}.get(rating, 0.05))
        
        # Covenant status
        is_breach = current_dscr < 0.75
        is_warning = 0.75 <= current_dscr < 0.90
        
        quarters_in_warning = 0
        if is_breach or is_warning:
            quarters_in_warning = random.randint(1, 4)
            
        covenant_status = {
            "dscr_covenant": 0.75,
            "is_dscr_breach": is_breach,
            "is_dscr_warning": is_warning,
            "is_leverage_breach": current_leverage > 6.5,
            "is_icr_breach": current_icr < 2.0,
            "quarters_in_warning": quarters_in_warning,
            "covenant_waiver_active": is_breach and random.random() < 0.12
        }
        
        # Linkages: randomly select 2 to 4 peers
        peers_possible = [pid for pid in borrower_ids if pid != bid]
        peers = random.sample(peers_possible, random.randint(2, 4))
        
        borrowers.append({
            "borrower_id": bid,
            "company_name": company_name,
            "sector_code": sector["code"],
            "sector_name": sector["name"],
            "loan_size_mm": loan_size,
            "tenor_years": tenor,
            "interest_rate": round(rate, 4),
            "lob": lob,
            "credit_quality": rating,
            "credit_score": round(credit_score, 1),
            "stress_arc": stress_arc,
            "current_dscr": current_dscr,
            "current_icr": current_icr,
            "current_leverage": current_leverage,
            "employee_count": employee_count,
            "city": city,
            "oem_dependency_pct": round(oem_dep, 1),
            "pd_estimate": pd_estimate,
            "lgd_estimate": round(lgd, 3),
            "financials": financials,
            "covenant_status": covenant_status,
            "supply_chain_peers": peers
        })
        
    # Write borrower universe
    with open(output_dir / "borrower_universe.json", "w") as f:
        json.dump(borrowers, f, indent=2)
        
    print(f"Generated {output_dir / 'borrower_universe.json'}")
    
    # 2. Generate News Headlines & Sector Sentiment Index
    print("Generating news articles and sentiment mapping...")
    headlines = []
    
    # Sector baseline sentiments
    sector_sentiment = {}
    for sector in SECTORS:
        # Determine average sentiment based on sector stress level
        if sector["stress_pct"] > 0.15:
            avg_sent = random.uniform(-0.6, -0.2)
            stress_rel = random.uniform(0.6, 0.9)
        else:
            avg_sent = random.uniform(-0.15, 0.3)
            stress_rel = random.uniform(0.1, 0.4)
            
        sector_sentiment[sector["code"]] = {
            "avg_sentiment": round(avg_sent, 3),
            "avg_stress_relevance": round(stress_rel, 3)
        }
        
    # Generate headlines
    news_templates = {
        "earnings": [
            "Corporate earnings fall short of expectations due to rising costs",
            "Operating margins contract as supply-chain disruptions squeeze profits",
            "Strong revenue growth fails to offset escalating operational overheads"
        ],
        "supply_chain": [
            "Critical component shortages halt production lines across key nodes",
            "Logistics bottlenecks delay key shipments, driving material costs higher",
            "OEM supplier warns of delivery defaults due to input constraints"
        ],
        "credit_event": [
            "Rating agency places multiple mid-market firms on downgrade watch",
            "Debt service capacities weaken as floating interest rates rise",
            "Covenant breaches spike across vulnerable mid-market borrower segments"
        ],
        "macro": [
            "Central bank hints at persistent interest rate hikes to curb inflation",
            "Energy price fluctuations pressure industrial operational cash flows",
            "Industrial input price index rises, showing compounding cost inflation"
        ]
    }
    
    dates = ["2025-11-12", "2025-11-28", "2025-12-05", "2025-12-19", "2026-01-08", "2026-01-20", "2026-02-04", "2026-02-22"]
    
    for sector in SECTORS:
        code = sector["code"]
        avg_sent = sector_sentiment[code]["avg_sentiment"]
        
        # Generate 6 sector-specific headlines
        for _ in range(6):
            cat = random.choice(list(news_templates.keys()))
            tmpl = random.choice(news_templates[cat])
            headline_text = f"{sector['name']}: {tmpl}"
            # Sentiment score revolves around sector average
            score = float(np.clip(avg_sent + random.uniform(-0.25, 0.25), -0.9, 0.9))
            headlines.append({
                "headline": headline_text,
                "sentiment_score": round(score, 3),
                "date": random.choice(dates),
                "category": cat,
                "sector_code": code
            })
            
    # Macro headlines (reusable by any sector search)
    for _ in range(12):
        cat = "macro"
        tmpl = random.choice(news_templates["macro"])
        headlines.append({
            "headline": f"MACRO: {tmpl}",
            "sentiment_score": round(random.uniform(-0.55, -0.1), 3),
            "date": random.choice(dates),
            "category": "macro",
            "sector_code": "MACRO"
        })
        
    with open(output_dir / "news_headlines.json", "w") as f:
        json.dump(headlines, f, indent=2)
    print(f"Generated {output_dir / 'news_headlines.json'}")
    
    with open(output_dir / "sector_sentiment_index.json", "w") as f:
        json.dump(sector_sentiment, f, indent=2)
    print(f"Generated {output_dir / 'sector_sentiment_index.json'}")
    
    # 3. Generate RAG Corpus (30,000 synthetic filings chunks, scaled down to 2,000 for efficiency)
    print("Synthesizing RAG filing chunks corpus...")
    
    rag_templates = {
        "risk_factors": [
            "We rely heavily on our top {oem_pct}% OEM partners for a significant portion of our revenues. A loss of any top-tier customer would materialise as a severe revenue contraction.",
            "Our leverage ratio currently sits at {lev}x net debt to EBITDA. If interest rates remain elevated or our DSCR drops below {dscr}x, we may face covenant compliance risks.",
            "Macroeconomic shifts, energy shortages, and geopolitical tensions represent compounding input cost inflation risks that could pressure our margins."
        ],
        "management_discussion": [
            "Operating cash flow was affected by extended payment terms from major buyers. Capital expenditures are being re-allocated to bolster liquidity profiles.",
            "We are actively monitoring our debt maturity profile. DSCR buffer is tight at {dscr}x, but management is exploring refinancing lines to increase liquidity.",
            "EBITDA margins stabilized at {margin}% this quarter, showing structural recovery from logistics backlogs."
        ],
        "covenant_compliance": [
            "The Credit Agreement contains financial covenants requiring a minimum DSCR of 0.75x and maximum Net Leverage of 6.5x. As of last filing, DSCR was {dscr}x.",
            "We obtained temporary waivers for the DSCR limit breach, which is currently at {dscr}x, but failure to remediate operations could lead to default triggers.",
            "Covenant compliance thresholds are currently respected, with leverage headroom sitting at {headroom}x EBITDA."
        ]
    }
    
    with open(output_dir / "rag_corpus.jsonl", "w") as f:
        chunk_counter = 1
        for b in borrowers:
            bid = b["borrower_id"]
            # Generate 4 filing sections per borrower
            for section in ["risk_factors", "management_discussion", "covenant_compliance", "outlook"]:
                year = random.choice([2024, 2025])
                
                # Format text
                if section == "risk_factors":
                    text = random.choice(rag_templates["risk_factors"]).format(
                        oem_pct=int(b["oem_dependency_pct"]),
                        lev=round(b["current_leverage"], 1),
                        dscr=round(b["current_dscr"], 2)
                    )
                elif section == "management_discussion":
                    text = random.choice(rag_templates["management_discussion"]).format(
                        dscr=round(b["current_dscr"], 2),
                        margin=int(b["financials"][-1]["ebitda_margin"] * 100)
                    )
                elif section == "covenant_compliance":
                    text = random.choice(rag_templates["covenant_compliance"]).format(
                        dscr=round(b["current_dscr"], 2),
                        headroom=round(max(0.1, 6.5 - b["current_leverage"]), 1)
                    )
                else: # outlook
                    text = f"For the fiscal year, {b['company_name']} anticipates demand growth in the {b['sector_name']} sector, offset by high borrowing costs and customer concentrations."
                    
                chunk = {
                    "chunk_id": f"CHK_{chunk_counter:07d}",
                    "borrower_id": bid,
                    "filing_year": year,
                    "section": section,
                    "text": text
                }
                f.write(json.dumps(chunk) + "\n")
                chunk_counter += 1
                
    print(f"Generated {output_dir / 'rag_corpus.jsonl'} (with {chunk_counter-1} chunks)")
    print("Data synthesis complete! PRISM is ready for operations.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="PRISM Synthesizer")
    parser.add_argument("--quick", action="store_true", help="Generate small set")
    parser.add_argument("--output", type=str, default=None, help="Output directory")
    args = parser.parse_args()
    
    num = 100 if args.quick else 500
    run_synthesis(num_borrowers=num, output_dir=args.output)
