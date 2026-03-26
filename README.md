# 🔬 F Food Label Compliance Analyser

An AI-powered web tool that checks packaged food labels against FSSAI regulations and provides health scores.

## Features
- ✅ FSSAI compliance checklist (FSS Act 2006, FSSR 2011)
- 📊 Health scoring algorithm (A–E grade)
- 🥗 Nutritional insights with daily value tracking
- 📁 Batch CSV analysis for multiple products
- 💡 AI-powered recommendations

## Regulations Covered
- Food Safety & Standards Act, 2006
- FSSR (Labelling & Display) Regulations, 2011
- FSSAI Trans Fat Regulations (≤0.2g/100g)
- WHO Daily Value Guidelines
- ICMR Nutrient Reference Values for Indians

## Setup & Run

```bash
pip install -r requirements.txt
streamlit run app.py
```

App opens at http://localhost:8501

## Project Structure
```
fssai_project/
app.py           # Main Streamlit application
requirements.txt # Python dependencies
README.md        # This file
```

## How It Works
1. Enter product nutritional info from the food label
2. Check which mandatory label fields are present
3. Click Analyse — get instant compliance report + health grade
4. View nutritional insights, daily value percentages, traffic light summary
5. Batch analyse multiple products via CSV upload

## Tech Stack
- Python, Streamlit, Pandas, Plotly
- Rule-based compliance engine mapped to FSSAI regulations
- Health scoring algorithm using WHO/ICMR reference values

## Built By
[Your Name] — AI & Data Science
FSSAI Internship Application, 2024
