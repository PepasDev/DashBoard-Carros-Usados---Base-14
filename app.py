import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
from io import BytesIO

st.set_page_config(page_title="Used Cars Dashboard (adaptado)", layout="wide")

CURRENT_YEAR = 2025  # ano usado para reconstruir 'year' a partir de 'age'


# -------------------------------------------------------------------
# Funções utilitárias
# -------------------------------------------------------------------

def clean_numeric(text):
    """Extrai apenas o valor numérico inicial de textos tipo '23.4 kmpl' ou '88 bhp'."""
    if pd.isna(text):
        return np.nan
    s = str(text).strip()
    s = s.replace(",", "").split()[0]
    try:
        return float(s)
    except:
        import re
        m = re.search(r"[-+]?\d*\.?\d+", s)
        if m:
            try:
                return float(m.group())
            except:
                return np.nan
        return np.nan


def load_csv(path_or_buffer):
    return pd.read_csv(path_or_buffer)


def preprocess(df):
    df = df.copy()

    # -------------------------------------------------------------------
    # 1) Construir coluna NAME a partir de brand + model
    # -------------------------------------------------------------------
    if "name" not in df.columns:
        b = df["brand"] if "brand" in df.columns else None
        m = df["model"] if "model" in df.columns else None

        if b is not None and m is not None:
            df["name"] = (b.astype(str) + " " + m.astype(str)).str.strip()
        elif b is not None:
            df["name"] = b.astype(str)
        elif m is not None:
            df["name"] = m.astype(str)
        else:
            df["name"] = "unknown"

    # -------------------------------------------------------------------
    # 2) Normalizar km_driven
    # -------------------------------------------------------------------
    if "km_driven" not in df.columns:
        if "km" in df.columns:
            df["km_driven"] = pd.to_numeric(df["km"], errors="coerce")
        else:
            df["km_driven"] = np.nan

    # -------------------------------------------------------------------
    # 3) Normalizar selling_price
    # -------------------------------------------------------------------
    if "selling_price" not in df.columns:
        if "price" in df.columns:
            df["selling_price"] = pd.to_numeric(df["price"], errors="coerce")
        else:
            df["selling_price"] = np.nan

    # -------------------------------------------------------------------
    # 4) Criar coluna YEAR a partir de AGE (se necessário)
    # -------------------------------------------------------------------
    if "year" not in df.columns:
        if "age" in df.columns:
            df["age"] = pd.to_numeric(df["age"], errors="coerce")
            df["year"] = (CURRENT_YEAR - df["age"]).round().astype("Int64")
        else:
            df["year"] = pd.NA

    # -------------------------------------------------------------------
    # 5) Garantir colunas básicas
    # -------------------------------------------------------------------
    if "fuel" not in df.columns:
        df["fuel"] = df.get("fuel_type", pd.NA)

    if "transmission" not in df.columns:
        df["transmission"] = df.get("trans", pd.NA)

    if "seller_type" not in df.columns:
        if "type" in df.columns:
            df["seller_type"] = df["type"]
        else:
            df["seller_type"] = pd.NA

    # -------------------------------------------------------------------
    # 6) Criar colunas limpas: mileage, engine, power
    # -------------------------------------------------------------------
    mapping = [
        ("mileage", "mileage_kmpl"),
        ("engine", "engine_cc"),
        ("power", "max_power_bhp"),
        ("max_power", "max_power_bhp"),
    ]

    for col_in, col_out in mapping:
        if col_in in df.columns:
            df[col_out] = df[col_in].apply(clean_numeric)
        else:
            if col_out not in df.columns:
                df[col_out] = np.nan

    # -------------------------------------------------------------------
    # 7) Price per km
    # -------------------------------------------------------------------
    df["price_per_km"] = df["selling_price"] / (df["km_driven"].replace(0, np.nan))

    # -------------------------------------------------------------------
    # 8) Remover duplicatas
    # -------------------------------------------------------------------
    df = df.drop_duplicates()

    # -------------------------------------------------------------------
    # 9) Flags de possíveis outliers
    # -------------------------------------------------------------------
    df["is_km_extreme"] = df["km_driven"] > 1_000_000
    df["is_price_extreme"] = df["selling_price"] > 2_000_000

    # ordenar por preço
    df = df.sort_values(by="selling_price", ascending=False)

    return df


# -------------------------------------------------------------------
# Carregar CSV
# -------------------------------------------------------------------

st.title("🚗 Used Car Market Dashboard")

uploaded_file = st.file_uploader(
    "Envie um CSV (opcional). Se você não enviar nada, será usado /mnt/data/output.csv",
    type=["csv"]
)

if uploaded_file is not None:
    df_raw = load_csv(uploaded_file)
else:
    try:
        df_raw = load_csv("/mnt/data/output.csv")
        st.info("Usando arquivo local `/mnt/data/output.csv`")
    except:
        st.error("Nenhum arquivo encontrado.")
        st.stop()

st.subheader("Preview do CSV original")
st.dataframe(df_raw.head(10), width="stretch")

# -------------------------------------------------------------------
# Pré-processamento
# -------------------------------------------------------------------

df = preprocess(df_raw)

with st.expander("Resumo do pré-processamento"):
    st.write(f"Linhas originais: {len(df_raw):,}")
    st.write(f"Linhas após remoção de duplicatas: {len(df):,}")
    miss = (df.isna().sum() / len(df) * 100).round(2).sort_values(ascending=False)
    st.dataframe(miss.to_frame("missing (%)"), width="stretch")


# -------------------------------------------------------------------
# Sidebar – Filtros
# -------------------------------------------------------------------

st.sidebar.header("Filtros")

# marca
if "brand" in df.columns:
    brands = sorted(df["brand"].dropna().unique())
else:
    brands = sorted(df["name"].str.split().str[0].dropna().unique())

selected_brands = st.sidebar.multiselect("Marca", brands)

# combustível
fuels = sorted(df["fuel"].dropna().unique())
selected_fuels = st.sidebar.multiselect("Combustível", fuels)

# transmissão
transmissions = sorted(df["transmission"].dropna().unique())
selected_transmissions = st.sidebar.multiselect("Transmissão", transmissions)

# localidade
if "location" in df.columns:
    locations = sorted(df["location"].dropna().unique())
    selected_locations = st.sidebar.multiselect("Localidade", locations)
else:
    selected_locations = None

# faixa de preço
min_price = int(df["selling_price"].min())
max_price = int(df["selling_price"].max())
price_range = st.sidebar.slider(
    "Faixa de preço (₹)",
    min_value=min_price,
    max_value=max_price,
    value=(min_price, max_price)
)

# faixa de km
min_km = int(df["km_driven"].min())
max_km = int(df["km_driven"].max())
km_range = st.sidebar.slider(
    "Faixa de km rodado",
    min_value=min_km,
    max_value=max_km,
    value=(min_km, max_km)
)

# anos
if df["year"].notna().any():
    years = sorted(df["year"].dropna().unique().astype(int))
    year_range = st.sidebar.slider(
        "Ano de fabricação",
        min_value=int(min(years)),
        max_value=int(max(years)),
        value=(int(min(years)), int(max(years)))
    )
else:
    year_range = None

# filtros extras
exclude_extremes = st.sidebar.checkbox("Excluir km > 1.000.000", value=True)
exclude_price_extreme = st.sidebar.checkbox("Excluir preço > ₹2.000.000", value=False)


# -------------------------------------------------------------------
# Aplicar filtros
# -------------------------------------------------------------------

filtered = df.copy()

if selected_brands:
    filtered = filtered[
        filtered.get("brand", filtered["name"].str.split().str[0]).isin(selected_brands)
    ]

if selected_fuels:
    filtered = filtered[filtered["fuel"].isin(selected_fuels)]

if selected_transmissions:
    filtered = filtered[filtered["transmission"].isin(selected_transmissions)]

if selected_locations:
    filtered = filtered[filtered["location"].isin(selected_locations)]

filtered = filtered[
    (filtered["selling_price"] >= price_range[0]) &
    (filtered["selling_price"] <= price_range[1])
]

filtered = filtered[
    (filtered["km_driven"] >= km_range[0]) &
    (filtered["km_driven"] <= km_range[1])
]

if year_range:
    filtered = filtered[
        (filtered["year"] >= year_range[0]) &
        (filtered["year"] <= year_range[1])
    ]

if exclude_extremes:
    filtered = filtered[~filtered["is_km_extreme"]]

if exclude_price_extreme:
    filtered = filtered[~filtered["is_price_extreme"]]


# -------------------------------------------------------------------
# KPIs
# -------------------------------------------------------------------

st.subheader("📊 Indicadores")

col1, col2, col3, col4 = st.columns(4)

col1.metric("Preço médio", f"₹ {filtered['selling_price'].mean():,.0f}")
col2.metric("Km médio", f"{filtered['km_driven'].mean():,.0f} km")
col3.metric("Idade média", f"{(CURRENT_YEAR - filtered['year']).mean():.1f} anos")
col4.metric("Veículos filtrados", f"{len(filtered):,}")


# -------------------------------------------------------------------
# Gráficos
# -------------------------------------------------------------------

st.subheader("💵 Preço médio por marca (Top 20)")

filtered["brand_calc"] = filtered.get("brand", filtered["name"].str.split().str[0])

brand_price = (
    filtered.groupby("brand_calc")["selling_price"]
    .mean()
    .sort_values(ascending=False)
    .head(20)
)

fig1 = px.bar(
    x=brand_price.values,
    y=brand_price.index,
    orientation="h",
    labels={"x": "Preço Médio", "y": "Marca"},
)
st.plotly_chart(fig1, width="stretch")

st.subheader("📉 Preço vs Km")

fig2 = px.scatter(
    filtered,
    x="km_driven",
    y="selling_price",
    color="fuel",
    hover_data=["name", "year"],
)
st.plotly_chart(fig2, width="stretch")

st.subheader("📈 Evolução do preço por ano")

if filtered["year"].notna().any():
    year_price = filtered.groupby("year")["selling_price"].mean()
    fig3 = px.line(
        x=year_price.index,
        y=year_price.values,
        markers=True,
        labels={"x": "Ano", "y": "Preço Médio"},
    )
    st.plotly_chart(fig3, width="stretch")
else:
    st.info("Coluna 'year' não disponível.")


# -------------------------------------------------------------------
# TABELA + DOWNLOAD
# -------------------------------------------------------------------

st.subheader("📋 Tabela filtrada")

cols_show = [
    "name", "brand_calc", "year", "km_driven", "selling_price",
    "fuel", "transmission", "seller_type", "location",
    "mileage_kmpl", "engine_cc", "max_power_bhp"
]

cols_show = [c for c in cols_show if c in filtered.columns]

st.dataframe(filtered[cols_show].head(200), width="stretch")


def df_to_csv_bytes(df):
    out = BytesIO()
    df.to_csv(out, index=False)
    out.seek(0)
    return out


st.download_button(
    "📥 Baixar CSV filtrado",
    data=df_to_csv_bytes(filtered),
    file_name="used_cars_filtered.csv",
    mime="text/csv",
)


# -------------------------------------------------------------------
# Fim
# -------------------------------------------------------------------
