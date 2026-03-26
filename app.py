import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime
import json
import re

st.set_page_config(
    page_title="NutriCheck — Food Label Intelligence",
    page_icon="🔬",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600&family=DM+Mono:wght@400;500&display=swap');

html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }

.main { background: #f7f9fc; }

.stApp > header { background: transparent; }

.hero-banner {
    background: linear-gradient(135deg, #003366 0%, #006633 100%);
    border-radius: 16px;
    padding: 2rem 2.5rem;
    margin-bottom: 1.5rem;
    color: white;
}
.hero-banner h1 { font-size: 2rem; font-weight: 600; margin: 0 0 0.4rem 0; }
.hero-banner p  { font-size: 1rem; opacity: 0.85; margin: 0; }

.metric-card {
    background: white;
    border-radius: 12px;
    padding: 1.2rem 1.5rem;
    box-shadow: 0 1px 6px rgba(0,0,0,0.07);
    text-align: center;
    margin-bottom: 1rem;
}
.metric-card .value { font-size: 2.2rem; font-weight: 600; line-height: 1; }
.metric-card .label { font-size: 0.85rem; color: #666; margin-top: 0.3rem; }

.compliance-item {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    padding: 0.6rem 0.9rem;
    border-radius: 8px;
    margin-bottom: 0.5rem;
    font-size: 0.9rem;
}
.pass  { background: #edfaf3; color: #1a7a4a; border-left: 3px solid #22c55e; }
.fail  { background: #fff0f0; color: #b91c1c; border-left: 3px solid #ef4444; }
.warn  { background: #fffbeb; color: #92400e; border-left: 3px solid #f59e0b; }

.section-card {
    background: white;
    border-radius: 14px;
    padding: 1.4rem 1.6rem;
    box-shadow: 0 1px 6px rgba(0,0,0,0.07);
    margin-bottom: 1.2rem;
}
.section-title {
    font-size: 1rem;
    font-weight: 600;
    color: #003366;
    margin-bottom: 1rem;
    padding-bottom: 0.5rem;
    border-bottom: 2px solid #f0f0f0;
}

.stButton > button {
    background: #003366;
    color: white;
    border: none;
    border-radius: 8px;
    padding: 0.6rem 1.8rem;
    font-family: 'DM Sans', sans-serif;
    font-weight: 500;
    font-size: 0.95rem;
    cursor: pointer;
    transition: background 0.2s;
}
.stButton > button:hover { background: #004488; }

.badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.78rem;
    font-weight: 500;
}
.badge-green  { background: #dcfce7; color: #16a34a; }
.badge-red    { background: #fee2e2; color: #dc2626; }
.badge-yellow { background: #fef9c3; color: #ca8a04; }
.badge-blue   { background: #dbeafe; color: #1d4ed8; }
</style>
""", unsafe_allow_html=True)

# ── FSSAI Compliance Engine ──────────────────────────────────────────────────

FSSAI_LIMITS = {
    "energy_kcal_per_100g":     {"max": None,  "min": None,  "label": "Energy (kcal/100g)"},
    "total_fat_g":              {"max": 100,   "min": None,  "label": "Total Fat (g/100g)"},
    "saturated_fat_g":          {"max": 20,    "min": None,  "label": "Saturated Fat (g/100g)",  "warning": 10},
    "trans_fat_g":              {"max": 0.2,   "min": None,  "label": "Trans Fat (g/100g)",      "critical": True},
    "cholesterol_mg":           {"max": 300,   "min": None,  "label": "Cholesterol (mg/100g)"},
    "sodium_mg":                {"max": 2000,  "min": None,  "label": "Sodium (mg/100g)",        "warning": 600},
    "total_carbohydrate_g":     {"max": 100,   "min": None,  "label": "Total Carbohydrate (g/100g)"},
    "total_sugar_g":            {"max": None,  "min": None,  "label": "Total Sugar (g/100g)",    "warning_pct": 0.15},
    "dietary_fiber_g":          {"max": None,  "min": None,  "label": "Dietary Fibre (g/100g)"},
    "protein_g":                {"max": None,  "min": None,  "label": "Protein (g/100g)"},
    "serving_size_g":           {"max": None,  "min": 1,     "label": "Serving Size (g)"},
}

MANDATORY_FIELDS = [
    "product_name", "brand_name", "net_quantity", "ingredient_list",
    "nutritional_info", "fssai_lic_no", "best_before", "manufacturer_address",
    "country_of_origin"
]

WHO_DAILY_VALUES = {
    "energy_kcal": 2000, "total_fat_g": 65, "saturated_fat_g": 20,
    "trans_fat_g": 2.2,  "sodium_mg": 2000, "total_sugar_g": 50,
    "protein_g": 50,     "dietary_fiber_g": 25
}

def compute_health_score(nutrients: dict) -> tuple:
    score = 100
    deductions = []

    trans = nutrients.get("trans_fat_g", 0)
    if trans > 0.2:
        score -= 30; deductions.append(f"Trans fat {trans}g exceeds the 0.2g/100g regulatory limit (-30)")
    elif trans > 0.1:
        score -= 15; deductions.append(f"Trans fat {trans}g elevated (-15)")

    sodium = nutrients.get("sodium_mg", 0)
    if sodium > 2000:
        score -= 20; deductions.append(f"Sodium {sodium}mg exceeds 2000mg limit (-20)")
    elif sodium > 600:
        score -= 10; deductions.append(f"Sodium {sodium}mg is high (-10)")

    sat_fat = nutrients.get("saturated_fat_g", 0)
    if sat_fat > 20:
        score -= 15; deductions.append(f"Saturated fat {sat_fat}g > 20g (-15)")
    elif sat_fat > 10:
        score -= 7;  deductions.append(f"Saturated fat {sat_fat}g is elevated (-7)")

    sugar = nutrients.get("total_sugar_g", 0)
    carbs = nutrients.get("total_carbohydrate_g", 1)
    if carbs > 0 and sugar / carbs > 0.5:
        score -= 10; deductions.append(f"High sugar ratio {sugar/carbs:.0%} of carbs (-10)")

    fiber = nutrients.get("dietary_fiber_g", 0)
    if fiber >= 6:    score += 5
    elif fiber >= 3:  score += 2

    protein = nutrients.get("protein_g", 0)
    if protein >= 10: score += 3
    elif protein >= 5: score += 1

    score = max(0, min(100, score))

    if score >= 75:   grade = ("A", "#16a34a", "Excellent")
    elif score >= 60: grade = ("B", "#2563eb", "Good")
    elif score >= 45: grade = ("C", "#d97706", "Average")
    elif score >= 30: grade = ("D", "#ea580c", "Poor")
    else:             grade = ("E", "#dc2626", "Very Poor")

    return score, grade, deductions

def check_fssai_compliance(nutrients: dict, label_fields: dict) -> list:
    results = []

    for field in MANDATORY_FIELDS:
        present = label_fields.get(field, False)
        results.append({
            "check": f"Mandatory field: {field.replace('_',' ').title()}",
            "status": "pass" if present else "fail",
            "detail": "Present on label" if present else "MISSING — required by labelling regulations"
        })

    trans = nutrients.get("trans_fat_g", 0)
    if trans <= 0.2:
        results.append({"check": "Trans Fat within limit (≤0.2g/100g)", "status": "pass", "detail": f"{trans}g/100g"})
    else:
        results.append({"check": "Trans Fat limit exceeded", "status": "fail", "detail": f"{trans}g/100g — regulatory limit is 0.2g"})

    sodium = nutrients.get("sodium_mg", 0)
    if sodium <= 2000:
        st_ = "pass" if sodium <= 600 else "warn"
        results.append({"check": "Sodium within acceptable range", "status": st_, "detail": f"{sodium}mg/100g"})
    else:
        results.append({"check": "Sodium exceeds limit", "status": "fail", "detail": f"{sodium}mg/100g — limit 2000mg"})

    sat = nutrients.get("saturated_fat_g", 0)
    if sat <= 20:
        st_ = "pass" if sat <= 10 else "warn"
        results.append({"check": "Saturated Fat within limit (≤20g)", "status": st_, "detail": f"{sat}g/100g"})
    else:
        results.append({"check": "Saturated Fat exceeds limit", "status": "fail", "detail": f"{sat}g — limit 20g"})

    fssai_no = label_fields.get("fssai_lic_no", False)
    results.append({
        "check": "Regulatory License Number on label",
        "status": "pass" if fssai_no else "fail",
        "detail": "Present" if fssai_no else "Missing — mandatory under FSS Act 2006"
    })

    veg = label_fields.get("veg_nonveg_symbol", False)
    results.append({
        "check": "Veg / Non-Veg Symbol",
        "status": "pass" if veg else "warn",
        "detail": "Present" if veg else "Missing — mandatory for all packaged foods"
    })

    allergen = label_fields.get("allergen_info", False)
    results.append({
        "check": "Allergen Declaration",
        "status": "pass" if allergen else "warn",
        "detail": "Present" if allergen else "Recommended — FSSR Schedule IV"
    })

    return results

def compute_dv_percentages(nutrients: dict) -> dict:
    dvs = {}
    for key, daily in WHO_DAILY_VALUES.items():
        val = nutrients.get(key, 0)
        if daily > 0:
            dvs[key] = round((val / daily) * 100, 1)
    return dvs

# ── Sidebar ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("## 🔬 NutriCheck")
    st.markdown("*Packaged Food Label Intelligence Tool*")
    st.markdown("---")
    st.markdown("**Standards & References:**")
    st.markdown("- Food Safety & Standards Act, 2006\n- Labelling & Display Regulations, 2011\n- Trans Fat Norms (≤0.2g/100g)\n- WHO Daily Value Guidelines\n- ICMR Nutrient Reference Values")
    st.markdown("---")
    st.markdown("**About**")
    st.caption("Built by [ Dhruvi ] · B.Tech AI & Data Science")
    st.caption("Analyses nutritional compliance of Indian packaged foods using rule-based scoring and WHO/ICMR benchmarks.")

# ── Hero ──────────────────────────────────────────────────────────────────────
st.markdown("""
<div class="hero-banner">
    <h1>🔬 NutriCheck — Packaged Food Label Analyser</h1>
    <p>Enter nutritional values from any packaged food label to get an instant compliance report, health grade, and improvement recommendations based on Indian food safety standards.</p>
</div>
""", unsafe_allow_html=True)

# ── Tabs ──────────────────────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs(["📋 Label Input & Analysis", "📊 Nutritional Insights", "📁 Batch Analysis"])

# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — INPUT
# ══════════════════════════════════════════════════════════════════════════════
with tab1:
    col_left, col_right = st.columns([1, 1], gap="large")

    with col_left:
        st.markdown('<div class="section-card"><div class="section-title">📦 Product Information</div>', unsafe_allow_html=True)

        product_name = st.text_input("Product Name", placeholder="e.g. Masala Oats")
        brand_name   = st.text_input("Brand Name",   placeholder="e.g. Quaker")
        category     = st.selectbox("Food Category", [
            "Breakfast Cereals", "Biscuits & Cookies", "Chips & Snacks",
            "Dairy Products", "Beverages", "Instant Noodles",
            "Bread & Bakery", "Chocolates & Confectionery", "Sauces & Condiments", "Other"
        ])
        net_qty    = st.text_input("Net Quantity", placeholder="e.g. 500g")
        serving_sz = st.number_input("Serving Size (g)", min_value=1.0, max_value=500.0, value=30.0, step=1.0)

        st.markdown('<div class="section-title" style="margin-top:1rem">✅ Label Fields Present?</div>', unsafe_allow_html=True)

        c1, c2 = st.columns(2)
        with c1:
            has_fssai   = st.checkbox("Lic. No. on Label", value=True)
            has_best    = st.checkbox("Best Before Date", value=True)
            has_mfg     = st.checkbox("Manufacturer Address", value=True)
            has_country = st.checkbox("Country of Origin", value=True)
            has_veg     = st.checkbox("Veg/Non-Veg Symbol", value=True)
        with c2:
            has_ingr    = st.checkbox("Ingredient List", value=True)
            has_nutri   = st.checkbox("Nutritional Info Table", value=True)
            has_allergen = st.checkbox("Allergen Declaration", value=False)
            has_batch   = st.checkbox("Batch / Lot Number", value=True)
            has_barcode = st.checkbox("Barcode / EAN", value=True)

        st.markdown('</div>', unsafe_allow_html=True)

    with col_right:
        st.markdown('<div class="section-card"><div class="section-title">🥗 Nutritional Values (per 100g)</div>', unsafe_allow_html=True)

        energy   = st.number_input("Energy (kcal)", 0.0, 900.0, 380.0, 1.0)
        protein  = st.number_input("Protein (g)", 0.0, 100.0, 8.5, 0.1)
        tot_carb = st.number_input("Total Carbohydrate (g)", 0.0, 100.0, 67.0, 0.1)
        sugar    = st.number_input("  ↳ of which Sugar (g)", 0.0, 100.0, 12.0, 0.1)
        fiber    = st.number_input("  ↳ Dietary Fibre (g)", 0.0, 50.0, 4.5, 0.1)
        tot_fat  = st.number_input("Total Fat (g)", 0.0, 100.0, 7.5, 0.1)
        sat_fat  = st.number_input("  ↳ Saturated Fat (g)", 0.0, 50.0, 1.5, 0.1)
        trans_fat= st.number_input("  ↳ Trans Fat (g)", 0.0, 5.0, 0.05, 0.01)
        chol     = st.number_input("Cholesterol (mg)", 0.0, 500.0, 0.0, 1.0)
        sodium   = st.number_input("Sodium (mg)", 0.0, 5000.0, 380.0, 1.0)

        st.markdown('</div>', unsafe_allow_html=True)

    # ── Analyse button ────────────────────────────────────────────────────────
    _, btn_col, _ = st.columns([2,1,2])
    with btn_col:
        analyse = st.button("🔍 Analyse Label", use_container_width=True)

    if analyse or "last_result" in st.session_state:

        # Build dicts
        nutrients = {
            "energy_kcal": energy, "protein_g": protein,
            "total_carbohydrate_g": tot_carb, "total_sugar_g": sugar,
            "dietary_fiber_g": fiber, "total_fat_g": tot_fat,
            "saturated_fat_g": sat_fat, "trans_fat_g": trans_fat,
            "cholesterol_mg": chol, "sodium_mg": sodium,
            "serving_size_g": serving_sz
        }
        label_fields = {
            "product_name": bool(product_name), "brand_name": bool(brand_name),
            "net_quantity": bool(net_qty), "ingredient_list": has_ingr,
            "nutritional_info": has_nutri, "fssai_lic_no": has_fssai,
            "best_before": has_best, "manufacturer_address": has_mfg,
            "country_of_origin": has_country, "veg_nonveg_symbol": has_veg,
            "allergen_info": has_allergen, "batch_no": has_batch,
            "barcode": has_barcode
        }

        score, grade, deductions = compute_health_score(nutrients)
        compliance = check_fssai_compliance(nutrients, label_fields)
        dvs = compute_dv_percentages(nutrients)

        st.session_state["last_result"] = (score, grade, deductions, compliance, dvs, nutrients, product_name, category)

        pass_c = sum(1 for c in compliance if c["status"] == "pass")
        fail_c = sum(1 for c in compliance if c["status"] == "fail")
        warn_c = sum(1 for c in compliance if c["status"] == "warn")

        st.markdown("---")
        st.markdown("### Results")

        # ── Metric row ────────────────────────────────────────────────────────
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.markdown(f'<div class="metric-card"><div class="value" style="color:{grade[1]}">{score}</div><div class="label">Health Score / 100</div></div>', unsafe_allow_html=True)
        with m2:
            st.markdown(f'<div class="metric-card"><div class="value" style="color:{grade[1]}">{grade[0]}</div><div class="label">Grade — {grade[2]}</div></div>', unsafe_allow_html=True)
        with m3:
            st.markdown(f'<div class="metric-card"><div class="value" style="color:#16a34a">{pass_c}</div><div class="label">Checks Passed</div></div>', unsafe_allow_html=True)
        with m4:
            clr = "#dc2626" if fail_c > 0 else "#d97706"
            st.markdown(f'<div class="metric-card"><div class="value" style="color:{clr}">{fail_c}</div><div class="label">Checks Failed</div></div>', unsafe_allow_html=True)

        # ── Compliance list ───────────────────────────────────────────────────
        st.markdown('<div class="section-card"><div class="section-title">📋 Label Compliance Checklist</div>', unsafe_allow_html=True)
        for item in compliance:
            icon = "✅" if item["status"] == "pass" else ("❌" if item["status"] == "fail" else "⚠️")
            st.markdown(f'<div class="compliance-item {item["status"]}">{icon} <strong>{item["check"]}</strong> — {item["detail"]}</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

        # ── Health score deductions ───────────────────────────────────────────
        if deductions:
            st.markdown('<div class="section-card"><div class="section-title">⚠️ Score Deductions</div>', unsafe_allow_html=True)
            for d in deductions:
                st.markdown(f'<div class="compliance-item fail">❌ {d}</div>', unsafe_allow_html=True)
            st.markdown('</div>', unsafe_allow_html=True)

        # ── Gauge chart ───────────────────────────────────────────────────────
        fig_gauge = go.Figure(go.Indicator(
            mode="gauge+number",
            value=score,
            title={"text": f"Health Score — Grade {grade[0]}", "font": {"size": 16}},
            gauge={
                "axis": {"range": [0, 100]},
                "bar": {"color": grade[1]},
                "steps": [
                    {"range": [0, 30],  "color": "#fee2e2"},
                    {"range": [30, 45], "color": "#fef3c7"},
                    {"range": [45, 60], "color": "#fef9c3"},
                    {"range": [60, 75], "color": "#dcfce7"},
                    {"range": [75, 100],"color": "#d1fae5"},
                ],
                "threshold": {"line": {"color": "black", "width": 2}, "thickness": 0.75, "value": score}
            }
        ))
        fig_gauge.update_layout(height=280, margin=dict(t=40, b=20, l=30, r=30))
        st.plotly_chart(fig_gauge, use_container_width=True)

# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — INSIGHTS
# ══════════════════════════════════════════════════════════════════════════════
with tab2:
    if "last_result" not in st.session_state:
        st.info("👈 Enter label data in Tab 1 and click Analyse to see nutritional insights.")
    else:
        score, grade, deductions, compliance, dvs, nutrients, pname, cat = st.session_state["last_result"]

        st.markdown(f"### Nutritional Insights — *{pname or 'Product'}*")

        # Daily value bar chart
        dv_labels = {
            "energy_kcal": "Energy", "total_fat_g": "Total Fat",
            "saturated_fat_g": "Sat. Fat", "trans_fat_g": "Trans Fat",
            "sodium_mg": "Sodium", "total_sugar_g": "Sugar",
            "protein_g": "Protein", "dietary_fiber_g": "Fibre"
        }
        dv_vals  = [dvs.get(k, 0) for k in dv_labels]
        dv_names = list(dv_labels.values())
        colors   = ["#ef4444" if v > 100 else ("#f59e0b" if v > 50 else "#22c55e") for v in dv_vals]

        fig_dv = go.Figure(go.Bar(
            x=dv_vals, y=dv_names, orientation="h",
            marker_color=colors,
            text=[f"{v}%" for v in dv_vals], textposition="outside"
        ))
        fig_dv.update_layout(
            title="% Daily Value per 100g (WHO/ICMR Reference)",
            xaxis_title="% of Daily Value",
            xaxis=dict(range=[0, max(max(dv_vals)*1.2, 110)]),
            height=360, margin=dict(l=100, r=60, t=50, b=40),
            plot_bgcolor="white", paper_bgcolor="white"
        )
        fig_dv.add_vline(x=100, line_dash="dash", line_color="red", annotation_text="100% DV")
        st.plotly_chart(fig_dv, use_container_width=True)

        # Macro split pie
        c1, c2 = st.columns(2)
        with c1:
            carb_cal  = nutrients["total_carbohydrate_g"] * 4
            prot_cal  = nutrients["protein_g"] * 4
            fat_cal   = nutrients["total_fat_g"] * 9
            total_cal = carb_cal + prot_cal + fat_cal or 1
            fig_pie = go.Figure(go.Pie(
                labels=["Carbohydrates", "Protein", "Fat"],
                values=[carb_cal, prot_cal, fat_cal],
                hole=0.45,
                marker_colors=["#3b82f6", "#22c55e", "#f59e0b"]
            ))
            fig_pie.update_layout(title="Macronutrient Calorie Split", height=300, margin=dict(t=50,b=20))
            st.plotly_chart(fig_pie, use_container_width=True)

        with c2:
            # Traffic light summary
            def tl(val, low, high, invert=False):
                if invert:
                    return "🟢" if val >= high else ("🟡" if val >= low else "🔴")
                return "🔴" if val > high else ("🟡" if val > low else "🟢")

            st.markdown("#### Traffic Light Summary")
            tl_data = {
                "Trans Fat":      tl(nutrients["trans_fat_g"], 0.1, 0.2),
                "Saturated Fat":  tl(nutrients["saturated_fat_g"], 10, 20),
                "Sodium":         tl(nutrients["sodium_mg"], 600, 2000),
                "Sugar":          tl(nutrients["total_sugar_g"], 10, 25),
                "Fibre":          tl(nutrients["dietary_fiber_g"], 3, 6, invert=True),
                "Protein":        tl(nutrients["protein_g"], 5, 10, invert=True),
            }
            for k, v in tl_data.items():
                st.markdown(f"{v} **{k}**")

        # Recommendations
        st.markdown("#### 💡 Recommendations")
        recs = []
        if nutrients["trans_fat_g"] > 0.1:
            recs.append("🔴 **Reduce trans fat** — current level approaches or exceeds the 0.2g/100g regulatory limit. Consider reformulation with healthier oils.")
        if nutrients["sodium_mg"] > 600:
            recs.append("🟡 **High sodium** — consider reducing salt content to align with WHO cardiovascular health guidelines.")
        if nutrients["dietary_fiber_g"] < 3:
            recs.append("🔵 **Low fibre** — adding whole grains or oats can significantly improve the nutritional profile.")
        if nutrients["total_sugar_g"] / max(nutrients["total_carbohydrate_g"], 1) > 0.4:
            recs.append("🟡 **High sugar ratio** — consider reducing added sugars to meet ICMR recommendations.")
        if not recs:
            recs.append("✅ **Good nutritional profile!** Minor optimisations in sodium or fibre may further improve the score.")
        for r in recs:
            st.markdown(r)

# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — BATCH
# ══════════════════════════════════════════════════════════════════════════════
with tab3:
    st.markdown("### 📁 Batch Label Analysis")
    st.markdown("Upload a CSV with multiple products to analyse all at once.")

    sample_data = pd.DataFrame({
        "product_name":         ["Masala Oats", "Cheese Crackers", "Mango Juice", "Protein Bar", "Instant Noodles"],
        "category":             ["Breakfast Cereals", "Biscuits & Cookies", "Beverages", "Breakfast Cereals", "Instant Noodles"],
        "energy_kcal":          [380, 490, 55, 420, 430],
        "protein_g":            [8.5, 7.0, 0.3, 22.0, 8.0],
        "total_carbohydrate_g": [67,  65,  13,  40,  72],
        "total_sugar_g":        [12,  18,  12,  18,  2],
        "dietary_fiber_g":      [4.5, 1.5, 0.0, 5.0, 2.0],
        "total_fat_g":          [7.5, 22,  0.1, 12,  16],
        "saturated_fat_g":      [1.5, 10,  0.0, 2.5, 7.5],
        "trans_fat_g":          [0.05,0.25, 0.0, 0.0, 0.3],
        "sodium_mg":            [380, 520, 15,  200, 950],
        "fssai_lic_no":         [True, True, True, False, True],
        "allergen_info":        [True, False, False, True, False],
        "veg_nonveg_symbol":    [True, True, True, True, True],
    })

    dl_csv = sample_data.to_csv(index=False)
    st.download_button("⬇️ Download Sample CSV", dl_csv, "sample_labels.csv", "text/csv")

    uploaded = st.file_uploader("Upload CSV", type=["csv"])
    df = pd.read_csv(uploaded) if uploaded else sample_data
    if not uploaded:
        st.info("Showing results for sample data. Upload your own CSV above.")

    results_rows = []
    for _, row in df.iterrows():
        n = row.to_dict()
        s, g, _ = compute_health_score(n)
        results_rows.append({
            "Product":      row.get("product_name", "—"),
            "Category":     row.get("category", "—"),
            "Health Score": s,
            "Grade":        g[0],
            "Trans Fat":    row.get("trans_fat_g", 0),
            "Sodium":       row.get("sodium_mg", 0),
            "Lic. No.":     "✅" if row.get("fssai_lic_no", False) else "❌",
            "Allergen":     "✅" if row.get("allergen_info", False) else "⚠️",
        })

    results_df = pd.DataFrame(results_rows)
    st.dataframe(results_df, use_container_width=True, hide_index=True)

    fig_bar = px.bar(
        results_df, x="Product", y="Health Score", color="Grade",
        color_discrete_map={"A":"#16a34a","B":"#2563eb","C":"#d97706","D":"#ea580c","E":"#dc2626"},
        title="Health Scores Across Products"
    )
    fig_bar.update_layout(height=350, plot_bgcolor="white", paper_bgcolor="white")
    fig_bar.add_hline(y=60, line_dash="dash", annotation_text="Acceptable threshold")
    st.plotly_chart(fig_bar, use_container_width=True)

    st.download_button(
        "⬇️ Download Analysis Report",
        results_df.to_csv(index=False),
        f"nutricheck_report_{datetime.now().strftime('%Y%m%d_%H%M')}.csv",
        "text/csv"
    )
