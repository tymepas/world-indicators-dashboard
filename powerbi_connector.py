"""
powerbi_connector.py
====================
Paste this script into Power BI Desktop:
  Get Data -> Python script -> OK

Power BI will detect all 7 dataframes automatically in the Navigator window.
Select all of them and click Load.

Requirements:
  - Python 3.12
  - pip install pandas numpy requests

Note: This script fetches live data from the World Bank API.
First load may take 5 to 10 minutes due to API pagination.
"""

import numpy as np
import pandas as pd
import requests
import time


# Countries metadata
url = "https://api.worldbank.org/v2/country?format=json&per_page=300"
data = requests.get(url, timeout=30).json()
countries = pd.DataFrame(data[1])
countries["region"]      = countries["region"].apply(lambda x: x["value"])
countries["incomeLevel"] = countries["incomeLevel"].apply(lambda x: x["value"])
countries["lendingType"] = countries["lendingType"].apply(lambda x: x["value"])
countries.drop(columns=["adminregion", "capitalCity"], inplace=True)
countries.rename(columns={"iso2Code": "country_id"}, inplace=True)


# Indicator groups
indicator_groups = {
    "economic_activity_growth": [
        "NY.GDP.MKTP.KD.ZG",   # GDP growth (annual %)
        "NY.GDP.PCAP.CD",       # GDP per capita (current US$)
    ],
    "labour_market_indicators": [
        "SL.UEM.TOTL.ZS",       # Unemployment, total
        "SL.UEM.1524.ZS",       # Unemployment, youth
        "SL.TLF.TOTL.IN",       # Labour force, total
    ],
    "trade_globalization": [
        "NE.EXP.GNFS.CD",       # Exports of goods and services
        "NE.IMP.GNFS.CD",       # Imports of goods and services
    ],
    "poverty_inequality": [
        "SI.POV.NAHC",           # Poverty headcount ratio
        "SI.POV.GINI",           # Gini index
    ],
    "environmental_indicators": [
        "EG.FEC.RNEW.ZS",       # Renewable energy consumption
        "AG.LND.FRST.ZS",       # Forest area (% of land area)
    ],
    "health_indicators": [
        "SP.DYN.LE00.IN",       # Life expectancy at birth
        "SP.DYN.IMRT.IN",       # Infant mortality rate
        "SH.H2O.BASW.ZS",       # Access to basic water services
        "SH.XPD.CHEX.GD.ZS",   # Current health expenditure (% of GDP)
        "SH.IMM.IDPT",           # Immunization, DPT
        "SH.IMM.MEAS",           # Immunization, measles
        "SH.MMR.RISK.ZS",       # Lifetime risk of maternal death
        "SH.DTH.COMM.ZS",       # Deaths from communicable diseases
        "SH.TBS.INCD",           # Tuberculosis incidence
        "SH.STA.BRTC.ZS",       # Births attended by skilled staff
        "SH.STA.MMRT",           # Maternal mortality ratio
        "SP.POP.65UP.TO.ZS",    # Population ages 65 and above
        "SH.HIV.INCD.ZS",       # HIV incidence rate
    ],
    "technology_indicators": [
        "IT.NET.USER.ZS",       # Internet users (% of population)
        "IT.CEL.SETS.P2",       # Mobile cellular subscriptions per 100
    ],
}


# Fetch with retry logic
base_url = "https://api.worldbank.org/v2/country/all/indicator/{}?format=json&per_page=1000&page={}"
category_dataframes = {}


def fetch_with_retry(url, retries=3, wait=5):
    for attempt in range(retries):
        try:
            response = requests.get(url, timeout=30)
            if response.status_code == 200:
                return response
        except requests.exceptions.ConnectionError:
            time.sleep(wait)
    return None


for category, indicators in indicator_groups.items():
    all_dfs = []
    for indicator_code in indicators:
        page = 1
        while True:
            url = base_url.format(indicator_code, page)
            response = fetch_with_retry(url)
            if response is None:
                break
            try:
                data = response.json()
            except Exception:
                break
            if len(data) < 2:
                break
            total_pages = data[0]["pages"]
            df = pd.json_normalize(data[1])
            df = df[[
                "country.id", "country.value", "indicator.id",
                "indicator.value", "date", "value"
            ]].rename(columns={
                "country.id":      "country_id",
                "country.value":   "country_value",
                "indicator.id":    "indicator_id",
                "indicator.value": "indicator_name",
                "date":            "year"
            })
            df = df[df["year"].astype(int) > 2015]
            all_dfs.append(df)
            if page >= total_pages:
                break
            page += 1
            time.sleep(0.5)

    non_empty = [d for d in all_dfs if not d.empty and not d["value"].isna().all()]
    if non_empty:
        category_dataframes[category] = pd.concat(non_empty, ignore_index=True)


# Merge with countries metadata
def safe_merge(df, countries):
    if df.empty:
        return pd.DataFrame()
    merged = pd.merge(df, countries, on="country_id", how="inner")
    drop_cols = [c for c in ["indicator_id", "name", "id"] if c in merged.columns]
    merged.drop(columns=drop_cols, inplace=True)
    return merged


economic      = safe_merge(category_dataframes.get("economic_activity_growth",   pd.DataFrame()), countries)
labour_market = safe_merge(category_dataframes.get("labour_market_indicators",   pd.DataFrame()), countries)
trade         = safe_merge(category_dataframes.get("trade_globalization",         pd.DataFrame()), countries)
poverty       = safe_merge(category_dataframes.get("poverty_inequality",          pd.DataFrame()), countries)
environment   = safe_merge(category_dataframes.get("environmental_indicators",    pd.DataFrame()), countries)
health        = safe_merge(category_dataframes.get("health_indicators",           pd.DataFrame()), countries)
technology    = safe_merge(category_dataframes.get("technology_indicators",       pd.DataFrame()), countries)
