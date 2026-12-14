"""
Custom CSS and reusable UI components.
"""

import streamlit as st

NAVY   = "#1F3864"
BLUE   = "#0070C0"
GREEN  = "#1A7244"
AMBER  = "#B35900"
RED    = "#C00000"
LGREY  = "#F4F6F9"
WHITE  = "#FFFFFF"

def inject_css():
    st.markdown(f"""
    <style>
    /* ── Global ── */
    html, body, [class*="css"] {{
        font-family: 'Inter', 'Segoe UI', sans-serif;
    }}
    .block-container {{
        padding-top: 1.5rem;
        padding-bottom: 2rem;
        max-width: 1200px;
    }}

    /* ── Sidebar ── */
    [data-testid="stSidebar"] {{
        background: {NAVY};
    }}
    [data-testid="stSidebar"] * {{
        color: #FFFFFF !important;
    }}
    [data-testid="stSidebar"] .stSelectbox label,
    [data-testid="stSidebar"] p {{
        color: #BDD7EE !important;
    }}

    /* ── Page header bar ── */
    .page-header {{
        background: {NAVY};
        color: white;
        padding: 0.75rem 1.5rem;
        border-radius: 8px;
        margin-bottom: 1.5rem;
        display: flex;
        align-items: center;
        gap: 0.75rem;
    }}
    .page-header h1 {{
        margin: 0;
        font-size: 1.3rem;
        font-weight: 700;
        color: white;
    }}
    .page-header span.sub {{
        font-size: 0.85rem;
        color: #BDD7EE;
        margin-left: auto;
    }}

    /* ── KPI cards ── */
    .kpi-card {{
        background: {WHITE};
        border-radius: 10px;
        padding: 1.2rem 1.5rem;
        border-left: 5px solid {BLUE};
        box-shadow: 0 1px 4px rgba(0,0,0,0.08);
    }}
    .kpi-card.green  {{ border-left-color: {GREEN}; }}
    .kpi-card.red    {{ border-left-color: {RED};   }}
    .kpi-card.amber  {{ border-left-color: {AMBER}; }}
    .kpi-card.navy   {{ border-left-color: {NAVY};  }}

    .kpi-label {{
        font-size: 0.75rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #666;
        margin-bottom: 0.3rem;
    }}
    .kpi-value {{
        font-size: 1.9rem;
        font-weight: 700;
        color: {NAVY};
        line-height: 1;
    }}
    .kpi-value.green  {{ color: {GREEN}; }}
    .kpi-value.red    {{ color: {RED};   }}
    .kpi-value.amber  {{ color: {AMBER}; }}
    .kpi-sub {{
        font-size: 0.78rem;
        color: #888;
        margin-top: 0.25rem;
    }}

    /* ── Alert banners ── */
    .alert-red {{
        background: #FFF0F0;
        border: 1px solid #FFCCCC;
        border-left: 5px solid {RED};
        border-radius: 8px;
        padding: 0.8rem 1.2rem;
        margin-bottom: 1rem;
        color: {RED};
        font-weight: 600;
    }}
    .alert-amber {{
        background: #FFFBF0;
        border: 1px solid #FFE4B5;
        border-left: 5px solid {AMBER};
        border-radius: 8px;
        padding: 0.8rem 1.2rem;
        margin-bottom: 1rem;
        color: {AMBER};
        font-weight: 600;
    }}
    .alert-green {{
        background: #F0FFF4;
        border: 1px solid #C3E6CB;
        border-left: 5px solid {GREEN};
        border-radius: 8px;
        padding: 0.8rem 1.2rem;
        margin-bottom: 1rem;
        color: {GREEN};
        font-weight: 600;
    }}

    /* ── Section titles ── */
    .section-title {{
        font-size: 0.85rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.08em;
        color: {NAVY};
        border-bottom: 2px solid {BLUE};
        padding-bottom: 0.3rem;
        margin: 1.5rem 0 1rem;
    }}

    /* ── Form panel ── */
    .form-panel {{
        background: {WHITE};
        border-radius: 10px;
        padding: 1.5rem;
        border: 1px solid #E0E6ED;
        margin-bottom: 1.5rem;
    }}

    /* ── Status badges ── */
    .badge {{
        display: inline-block;
        padding: 2px 10px;
        border-radius: 20px;
        font-size: 0.75rem;
        font-weight: 600;
    }}
    .badge-green  {{ background:#E8F5E9; color:{GREEN}; }}
    .badge-red    {{ background:#FFEBEE; color:{RED};   }}
    .badge-amber  {{ background:#FFF8E1; color:{AMBER}; }}
    .badge-blue   {{ background:#E3F2FD; color:{BLUE};  }}

    /* ── Metric override ── */
    [data-testid="stMetric"] {{
        background: {WHITE};
        border-radius: 10px;
        padding: 1rem 1.2rem;
        border-left: 5px solid {BLUE};
        box-shadow: 0 1px 4px rgba(0,0,0,0.07);
    }}
    [data-testid="stMetricLabel"] {{ font-size: 0.75rem; color: #666; }}
    [data-testid="stMetricValue"] {{ font-size: 1.7rem; color: {NAVY}; font-weight:700; }}
    </style>
    """, unsafe_allow_html=True)


def page_header(icon: str, title: str, subtitle: str = ""):
    sub_html = f'<span class="sub">{subtitle}</span>' if subtitle else ""
    st.markdown(f"""
    <div class="page-header">
        <span style="font-size:1.5rem">{icon}</span>
        <h1>{title}</h1>
        {sub_html}
    </div>
    """, unsafe_allow_html=True)


def kpi_card(label: str, value: str, sub: str = "", color: str = "blue"):
    st.markdown(f"""
    <div class="kpi-card {color}">
        <div class="kpi-label">{label}</div>
        <div class="kpi-value {color}">{value}</div>
        <div class="kpi-sub">{sub}</div>
    </div>
    """, unsafe_allow_html=True)


def section_title(text: str):
    st.markdown(f'<div class="section-title">{text}</div>', unsafe_allow_html=True)


def alert(msg: str, level: str = "amber"):
    icon = {"red": "🔴", "amber": "⚠️", "green": "✅"}.get(level, "ℹ️")
    st.markdown(f'<div class="alert-{level}">{icon}  {msg}</div>',
                unsafe_allow_html=True)


def fmt_eur(val: float) -> str:
    if val is None or (isinstance(val, float) and val != val):
        return "—"
    sign = "-" if val < 0 else ""
    return f"{sign}{abs(val):,.0f} €".replace(",", ".")


BADGE_CSS = {
    "Cobrado":    ("background:#eaf3de;color:#3b6d11", "Cobrado"),
    "Pagado":     ("background:#eaf3de;color:#3b6d11", "Pagado"),
    "Pendiente":  ("background:#faeeda;color:#854f0b", "Pendiente"),
    "Vencido":    ("background:#fcebeb;color:#a32d2d", "Vencido"),
    "Parcialmente cobrado": ("background:#e6f1fb;color:#185fa5", "Parcial"),
    "Cancelado":  ("background:#f1efe8;color:#5f5e5a", "Cancelado"),
    "Activo":     ("background:#eaf3de;color:#3b6d11", "Activo"),
    "Vence pronto": ("background:#faeeda;color:#854f0b", "Vence pronto"),
}

def badge(estado: str) -> str:
    css, label = BADGE_CSS.get(estado, ("background:#f1efe8;color:#5f5e5a", estado))
    return f'<span style="display:inline-block;font-size:11px;padding:2px 8px;border-radius:4px;font-weight:500;{css}">{label}</span>'

def kpi_row(items: list):
    """Render a row of KPI metric cards. Each item: {label, value, delta?, color?}"""
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        with col:
            delta = item.get("delta")
            st.metric(item["label"], item["value"], delta=delta)

def alert_card(title: str, num: str, amount: str, color: str) -> str:
    colors = {"danger": "#e24b4a", "warning": "#f2a600", "info": "#257de0"}
    c = colors.get(color, "#888")
    return f"""<div style="background:white;border:0.5px solid #e0e0e0;border-left:3px solid {c};border-radius:0 10px 10px 0;padding:14px 16px;cursor:pointer;">
<div style="font-size:24px;font-weight:500;color:#1a1a1a">{num}</div>
<div style="font-size:11px;color:#888;margin-top:2px">{title}</div>
<div style="font-size:13px;font-weight:500;margin-top:6px;color:{c}">{amount}</div>
</div>"""

def sidebar_logo():
    st.sidebar.markdown(f"""
    <div style="text-align:center; padding: 1.5rem 0 1rem;">
        <div style="font-size:2rem; font-weight:900; letter-spacing:0.05em;
                    color:white; line-height:1;">ARRELS</div>
        <div style="font-size:0.7rem; color:#BDD7EE; letter-spacing:0.15em;
                    text-transform:uppercase; margin-top:0.2rem;">Barcelona</div>
        <div style="border-top:1px solid rgba(255,255,255,0.15);
                    margin-top:1rem; padding-top:0.5rem;
                    font-size:0.65rem; color:#8FB0CC;">
            Cash Flow Semanal
        </div>
    </div>
    """, unsafe_allow_html=True)
