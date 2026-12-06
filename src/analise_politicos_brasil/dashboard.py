"""Painel Streamlit para explorar resumos locais das fontes oficiais."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from analise_politicos_brasil.descritiva import (
    audit_ceap,
    audit_ceaps,
    read_ceap_archive,
    read_ceaps_csv,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
MONTH_NAMES = {
    1: "Jan",
    2: "Fev",
    3: "Mar",
    4: "Abr",
    5: "Mai",
    6: "Jun",
    7: "Jul",
    8: "Ago",
    9: "Set",
    10: "Out",
    11: "Nov",
    12: "Dez",
}
RREO_EXECUTION_LABELS = {
    "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)": "Empenhadas acumuladas",
    "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)": "Liquidadas acumuladas",
}
RREO_TOTAL_LINES = {
    "DESPESAS (EXCETO INTRA": "Fora do intraorçamentário (I)",
    "DESPESAS (INTRA-ORÇAMENTÁRIAS": "Intraorçamentárias (II)",
    "TOTAL": "Total (III = I + II)",
}


def _dashboard_file_signature() -> tuple[tuple[str, int, int], ...]:
    sources = (
        (PROCESSED_DATA_DIR / "camara", "ceap_*_resumo.csv"),
        (PROCESSED_DATA_DIR / "senado", "ceaps_*_resumo.csv"),
        (PROCESSED_DATA_DIR / "siconfi", "rreo_*_resumo.csv"),
        (RAW_DATA_DIR / "camara", "ceap_*.csv.zip"),
        (RAW_DATA_DIR / "senado", "ceaps_*.csv"),
    )
    return tuple(
        (str(path), path.stat().st_mtime_ns, path.stat().st_size)
        for directory, pattern in sources
        for path in sorted(directory.glob(pattern))
    )


def _read_summaries(
    directory: Path,
    pattern: str,
    required_columns: set[str],
) -> list[pd.DataFrame]:
    frames = []
    for path in sorted(directory.glob(pattern)):
        data = pd.read_csv(path, encoding="utf-8-sig")
        missing = required_columns - set(data.columns)
        if missing:
            raise ValueError(
                f"Resumo inválido em {path.name}; faltam colunas: {sorted(missing)}"
            )
        data["arquivo_origem"] = path.name
        frames.append(data)
    return frames


@st.cache_data(show_spinner=False)
def load_processed_data(
    file_signature: tuple[tuple[str, int, int], ...],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Carrega resumos processados para gráficos sem acessar registros brutos."""
    ceap_frames = _read_summaries(
        PROCESSED_DATA_DIR / "camara",
        "ceap_*_resumo.csv",
        {
            "numAno",
            "quantidade_registros",
            "total_liquido_reportado",
        },
    )
    ceaps_frames = _read_summaries(
        PROCESSED_DATA_DIR / "senado",
        "ceaps_*_resumo.csv",
        {
            "ANO",
            "quantidade_registros",
            "total_reembolsado_reportado",
        },
    )
    rreo_frames = _read_summaries(
        PROCESSED_DATA_DIR / "siconfi",
        "rreo_*_resumo.csv",
        {"cod_conta", "conta", "coluna", "valor"},
    )

    ceap = pd.concat(ceap_frames, ignore_index=True) if ceap_frames else pd.DataFrame()
    ceaps = (
        pd.concat(ceaps_frames, ignore_index=True)
        if ceaps_frames
        else pd.DataFrame()
    )
    rreo = pd.concat(rreo_frames, ignore_index=True) if rreo_frames else pd.DataFrame()

    if not ceap.empty:
        ceap["numAno"] = pd.to_numeric(ceap["numAno"], errors="raise")
        if "numMes" in ceap:
            ceap["numMes"] = pd.to_numeric(ceap["numMes"], errors="coerce")
        for column in (
            "quantidade_registros",
            "total_documentos",
            "total_glosas",
            "total_liquido_reportado",
            "total_restituicoes_reportadas",
        ):
            if column in ceap:
                ceap[column] = pd.to_numeric(ceap[column], errors="raise")
    if not ceaps.empty:
        ceaps["ANO"] = pd.to_numeric(ceaps["ANO"], errors="raise")
        if "MÊS" in ceaps:
            ceaps["MÊS"] = pd.to_numeric(ceaps["MÊS"], errors="coerce")
        for column in ("quantidade_registros", "total_reembolsado_reportado"):
            ceaps[column] = pd.to_numeric(ceaps[column], errors="raise")
    if not rreo.empty:
        rreo["valor"] = pd.to_numeric(rreo["valor"], errors="raise")
        metadata = rreo["arquivo_origem"].str.extract(
            r"rreo_(?P<ente>\d+)_(?P<ano>\d{4})_bimestre_(?P<bimestre>\d+)_resumo"
        )
        if metadata.isna().any().any():
            raise ValueError("Não foi possível ler ente/ano/bimestre do resumo SICONFI.")
        rreo = pd.concat([rreo, metadata.astype(int)], axis=1)

    return ceap, ceaps, rreo


@st.cache_data(show_spinner="Auditando arquivos locais...")
def load_source_audits(
    file_signature: tuple[tuple[str, int, int], ...],
) -> tuple[dict[int, dict[str, int]], dict[int, dict[str, int | float]]]:
    ceap_audits = {
        int(path.name.split("_")[1].split(".")[0]): audit_ceap(
            read_ceap_archive(path)
        )
        for path in sorted((RAW_DATA_DIR / "camara").glob("ceap_*.csv.zip"))
    }
    ceaps_audits = {
        int(path.stem.split("_")[1]): audit_ceaps(read_ceaps_csv(path))
        for path in sorted((RAW_DATA_DIR / "senado").glob("ceaps_*.csv"))
    }
    return ceap_audits, ceaps_audits


def _format_brl(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "—"
    formatted = f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def _format_count(value: float | int) -> str:
    return f"{int(value):,}".replace(",", ".")


def _format_percent(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "—"
    return f"{value:.1f}%".replace(".", ",")


def _available_years(data: pd.DataFrame, column: str) -> list[int]:
    if data.empty:
        return []
    return sorted(data[column].dropna().astype(int).unique().tolist())


def _rreo_label(row: pd.Series) -> str:
    entity_names = {3550308: "Município de São Paulo"}
    entity_id = int(row["ente"])
    entity_name = entity_names.get(entity_id, f"Ente {entity_id}")
    return f"{entity_name} · {int(row['ano'])} · {int(row['bimestre'])}º bimestre"


def _rreo_primary_scope(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty or "cod_conta" not in data:
        return data.iloc[0:0]
    return data.loc[
        data["cod_conta"].astype("string").eq("RREO2TotalDespesas")
    ].copy()


def _rreo_totals(data: pd.DataFrame) -> dict[str, float]:
    if data.empty:
        return {}
    data = _rreo_primary_scope(data)
    if data.empty:
        return {}
    is_total = data["conta"].astype("string").str.upper().str.startswith(
        "DESPESAS (EXCETO INTRA", na=False
    )
    totals = data[is_total & data["coluna"].isin(RREO_EXECUTION_LABELS)].copy()
    return {
        RREO_EXECUTION_LABELS[row["coluna"]]: float(row["valor"])
        for _, row in totals.iterrows()
    }


def _rreo_budget_breakdown(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        return pd.DataFrame()
    data = _rreo_primary_scope(data)
    if data.empty:
        return pd.DataFrame()
    execution = data.loc[data["coluna"].isin(RREO_EXECUTION_LABELS)].copy()
    account_labels = execution["conta"].astype("string").str.upper()
    execution["grupo"] = pd.NA
    for prefix, label in RREO_TOTAL_LINES.items():
        execution.loc[account_labels.str.startswith(prefix, na=False), "grupo"] = label
    execution = execution.loc[execution["grupo"].notna()]
    if execution.empty:
        return pd.DataFrame()

    breakdown = execution.pivot_table(
        index="grupo",
        columns="coluna",
        values="valor",
        aggfunc="sum",
    )
    breakdown = breakdown.rename(
        columns={
            "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)": "Empenhado acumulado",
            "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)": "Liquidado acumulado",
        }
    )
    order = list(RREO_TOTAL_LINES.values())
    return breakdown.reindex(order).reset_index()


def _rreo_account_details(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        return pd.DataFrame()
    data = _rreo_primary_scope(data)
    if data.empty:
        return pd.DataFrame()
    execution = data.loc[data["coluna"].isin(RREO_EXECUTION_LABELS)].copy()
    aggregate_lines = execution["conta"].astype("string").str.upper().str.startswith(
        ("DESPESAS (", "TOTAL"), na=False
    )
    execution = execution.loc[~aggregate_lines]
    if execution.empty:
        return pd.DataFrame()

    details = execution.pivot_table(
        index=["cod_conta", "conta"],
        columns="coluna",
        values="valor",
        aggfunc="sum",
    ).rename(
        columns={
            "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)": "Empenhado acumulado",
            "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)": "Liquidado acumulado",
        }
    )
    details = details.reset_index()
    if {"Empenhado acumulado", "Liquidado acumulado"} <= set(details.columns):
        details["Diferença empenhado - liquidado"] = (
            details["Empenhado acumulado"] - details["Liquidado acumulado"]
        )
        details["Liquidado / empenhado (%)"] = (
            details["Liquidado acumulado"]
            .div(details["Empenhado acumulado"].where(details["Empenhado acumulado"].ne(0)))
            .mul(100)
        )
    if "Liquidado acumulado" in details:
        details = details.sort_values("Liquidado acumulado", ascending=False)
    return details


def _monthly_breakdown(
    data: pd.DataFrame,
    year: int,
    year_column: str,
    month_column: str,
    count_column: str,
    value_column: str,
) -> pd.DataFrame:
    if data.empty or month_column not in data:
        return pd.DataFrame()
    selected = data.loc[
        data[year_column].eq(year) & data[month_column].notna()
    ]
    monthly = (
        selected.groupby(month_column, as_index=False)
        .agg(registros=(count_column, "sum"), valor=(value_column, "sum"))
        .sort_values(month_column)
    )
    if monthly.empty:
        return pd.DataFrame()
    annual_total = monthly["valor"].sum()
    monthly["variacao"] = monthly["valor"].pct_change().mul(100)
    monthly["participacao"] = (
        monthly["valor"].div(annual_total).mul(100) if annual_total else pd.NA
    )
    return pd.DataFrame(
        {
            "Mês": monthly[month_column].map(
                lambda value: MONTH_NAMES.get(int(value), "Sem mês")
            ),
            "Registros": monthly["registros"].map(_format_count),
            "Valor reportado": monthly["valor"].map(_format_brl),
            "Variação mensal": monthly["variacao"].map(_format_percent),
            "Participação anual": monthly["participacao"].map(_format_percent),
        }
    )


def _category_breakdown(
    data: pd.DataFrame,
    year: int,
    year_column: str,
    category_column: str,
    count_column: str,
    value_column: str,
) -> pd.DataFrame:
    if data.empty or category_column not in data:
        return pd.DataFrame()
    categories = (
        data.loc[data[year_column].eq(year)]
        .groupby(category_column, dropna=False, as_index=False)
        .agg(registros=(count_column, "sum"), valor=(value_column, "sum"))
        .sort_values("valor", ascending=False)
    )
    if categories.empty:
        return pd.DataFrame()
    categories[category_column] = categories[category_column].fillna("Sem categoria")
    total = categories["valor"].sum()
    categories["participacao"] = (
        categories["valor"].div(total).mul(100) if total else pd.NA
    )
    return pd.DataFrame(
        {
            "Categoria informada pela fonte": categories[category_column],
            "Registros": categories["registros"].map(_format_count),
            "Valor reportado": categories["valor"].map(_format_brl),
            "Participação anual": categories["participacao"].map(_format_percent),
        }
    )


def _monthly_chart(
    data: pd.DataFrame,
    year: int,
    year_column: str,
    month_column: str,
    value_column: str,
    title: str,
    color: str,
) -> None:
    if data.empty or month_column not in data:
        st.info("Não há resumo mensal disponível para esta fonte.")
        return
    monthly = (
        data.loc[data[year_column].eq(year)]
        .groupby(month_column, as_index=False)[value_column]
        .sum()
        .sort_values(month_column)
    )
    if monthly.empty:
        st.info(f"Não há registros para {year}.")
        return
    monthly["mês"] = monthly[month_column].map(MONTH_NAMES)
    fig = px.line(
        monthly,
        x="mês",
        y=value_column,
        markers=True,
        title=title,
        template="plotly_dark",
        color_discrete_sequence=[color],
    )
    fig.update_layout(
        height=330,
        margin=dict(l=12, r=12, t=55, b=12),
        xaxis_title=None,
        yaxis_title=None,
        hovermode="x unified",
    )
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f", separatethousands=True)
    fig.update_traces(hovertemplate="%{x}<br>R$ %{y:,.2f}<extra></extra>")
    st.plotly_chart(fig, width="stretch")


def _category_chart(
    data: pd.DataFrame,
    year: int,
    year_column: str,
    category_column: str,
    value_column: str,
    title: str,
    color: str,
) -> None:
    if data.empty or category_column not in data:
        st.info("Este resumo não contém detalhamento por categoria.")
        return
    categories = (
        data.loc[data[year_column].eq(year)]
        .groupby(category_column, dropna=False, as_index=False)[value_column]
        .sum()
    )
    categories[category_column] = categories[category_column].fillna("Sem categoria")
    categories = categories.sort_values(value_column, ascending=False).head(10)
    if categories.empty:
        st.info(f"Não há categorias disponíveis para {year}.")
        return
    fig = px.bar(
        categories.sort_values(value_column),
        x=value_column,
        y=category_column,
        orientation="h",
        title=title,
        template="plotly_dark",
        color_discrete_sequence=[color],
    )
    fig.update_layout(
        height=430,
        margin=dict(l=12, r=12, t=55, b=12),
        xaxis_title=None,
        yaxis_title=None,
    )
    fig.update_xaxes(tickprefix="R$ ", tickformat=",.0f", separatethousands=True)
    fig.update_traces(hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>")
    st.plotly_chart(fig, width="stretch")


def _render_overview(
    ceap: pd.DataFrame,
    ceaps: pd.DataFrame,
    rreo: pd.DataFrame,
    ceap_year: int | None,
    ceaps_year: int | None,
    rreo_dataset: str | None,
) -> None:
    st.subheader("Visão conjunta, conceitos separados")
    st.caption(
        "Os valores abaixo pertencem a universos e exercícios diferentes; "
        "não devem ser somados nem interpretados como uma classificação."
    )
    with st.expander("O que cada valor mede?"):
        st.markdown(
            """
            - **CEAP — Câmara:** reembolsos de deputados; o cartão mostra o
              valor líquido (`vlrLiquido`) informado pela Câmara.
            - **CEAPS — Senado:** reembolsos de senadores; o cartão mostra
              `VALOR_REEMBOLSADO`, sem subtrair valores por conta própria.
            - **SICONFI — município:** execução orçamentária do ente; empenho
              e liquidação são estágios distintos e não representam pagamento.
            - Os exercícios exibidos podem ser diferentes. As séries são
              nominais e ainda não foram ajustadas pelo IPCA nem pela população.
            """
        )
    selected_rreo = (
        rreo.loc[rreo["dataset"].eq(rreo_dataset)] if rreo_dataset else rreo.iloc[0:0]
    )
    rreo_totals = _rreo_totals(selected_rreo)

    cards = st.columns(4)
    ceap_total = (
        ceap.loc[ceap["numAno"].eq(ceap_year), "total_liquido_reportado"].sum()
        if ceap_year is not None and not ceap.empty
        else None
    )
    ceaps_total = (
        ceaps.loc[ceaps["ANO"].eq(ceaps_year), "total_reembolsado_reportado"].sum()
        if ceaps_year is not None and not ceaps.empty
        else None
    )
    cards[0].metric(f"Câmara · CEAP · {ceap_year or '—'}", _format_brl(ceap_total))
    cards[1].metric(
        f"Senado · CEAPS · {ceaps_year or '—'}", _format_brl(ceaps_total)
    )
    cards[2].metric(
        "SICONFI · empenhadas",
        _format_brl(rreo_totals.get("Empenhadas acumuladas")),
    )
    cards[3].metric(
        "SICONFI · liquidadas",
        _format_brl(rreo_totals.get("Liquidadas acumuladas")),
    )

    st.caption(
        "CEAP: valor líquido reportado pela Câmara. CEAPS: valor reembolsado "
        "reportado pelo Senado. SICONFI: RREO, acumulado até o bimestre "
        "selecionado, despesas exceto intraorçamentárias."
    )
    if not selected_rreo.empty:
        st.caption(f"Relatório SICONFI selecionado: {_rreo_label(selected_rreo.iloc[0])}.")
    chart_columns = st.columns(2)
    with chart_columns[0]:
        st.markdown("#### Câmara · CEAP")
        if ceap_year is not None:
            _monthly_chart(
                ceap,
                ceap_year,
                "numAno",
                "numMes",
                "total_liquido_reportado",
                "Valor líquido reportado por mês",
                "#45c4a0",
            )
    with chart_columns[1]:
        st.markdown("#### Senado · CEAPS")
        if ceaps_year is not None:
            _monthly_chart(
                ceaps,
                ceaps_year,
                "ANO",
                "MÊS",
                "total_reembolsado_reportado",
                "Valor reembolsado reportado por mês",
                "#8b83f6",
            )


def _render_allowances(
    ceap: pd.DataFrame,
    ceaps: pd.DataFrame,
    ceap_year: int | None,
    ceaps_year: int | None,
) -> None:
    st.subheader("Cotas parlamentares")
    st.info(
        "CEAP e CEAPS são regimes de reembolso distintos. Os gráficos são "
        "separados e não representam o custo total das respectivas Casas."
    )
    st.caption(
        "A linha mensal soma os valores reportados em cada mês. A variação "
        "mês a mês é nominal e pode refletir sazonalidade, registros tardios "
        "ou diferenças de calendário; não é uma medida de desempenho."
    )
    columns = st.columns(2)
    with columns[0]:
        st.markdown("#### Câmara · CEAP")
        if ceap_year is not None:
            _monthly_chart(
                ceap,
                ceap_year,
                "numAno",
                "numMes",
                "total_liquido_reportado",
                "Líquido reportado por mês",
                "#45c4a0",
            )
            st.markdown("##### Detalhamento mensal")
            monthly = _monthly_breakdown(
                ceap,
                ceap_year,
                "numAno",
                "numMes",
                "quantidade_registros",
                "total_liquido_reportado",
            )
            if monthly.empty:
                st.info("Este resumo CEAP não contém mês para detalhamento.")
            else:
                st.dataframe(monthly, hide_index=True, width="stretch")
            _category_chart(
                ceap,
                ceap_year,
                "numAno",
                "txtDescricao",
                "total_liquido_reportado",
                "Maiores grupos por descrição",
                "#45c4a0",
            )
            st.markdown("##### Todas as descrições disponíveis")
            categories = _category_breakdown(
                ceap,
                ceap_year,
                "numAno",
                "txtDescricao",
                "quantidade_registros",
                "total_liquido_reportado",
            )
            if categories.empty:
                st.info("Este resumo CEAP não contém descrição de subcota.")
            else:
                st.dataframe(categories, hide_index=True, width="stretch")
        else:
            st.info("Nenhum resumo da CEAP foi processado.")
    with columns[1]:
        st.markdown("#### Senado · CEAPS")
        if ceaps_year is not None:
            _monthly_chart(
                ceaps,
                ceaps_year,
                "ANO",
                "MÊS",
                "total_reembolsado_reportado",
                "Reembolsado reportado por mês",
                "#8b83f6",
            )
            st.markdown("##### Detalhamento mensal")
            monthly = _monthly_breakdown(
                ceaps,
                ceaps_year,
                "ANO",
                "MÊS",
                "quantidade_registros",
                "total_reembolsado_reportado",
            )
            if monthly.empty:
                st.info("Este resumo CEAPS não contém mês para detalhamento.")
            else:
                st.dataframe(monthly, hide_index=True, width="stretch")
            _category_chart(
                ceaps,
                ceaps_year,
                "ANO",
                "TIPO_DESPESA",
                "total_reembolsado_reportado",
                "Maiores grupos por tipo de despesa",
                "#8b83f6",
            )
            st.markdown("##### Todos os tipos de despesa disponíveis")
            categories = _category_breakdown(
                ceaps,
                ceaps_year,
                "ANO",
                "TIPO_DESPESA",
                "quantidade_registros",
                "total_reembolsado_reportado",
            )
            if categories.empty:
                st.info("Este resumo CEAPS não contém tipo de despesa.")
            else:
                st.dataframe(categories, hide_index=True, width="stretch")
        else:
            st.info("Nenhum resumo da CEAPS foi processado.")


def _render_public_budget(
    rreo: pd.DataFrame,
    dataset_id: str | None,
    dataset_label: str | None,
) -> None:
    st.subheader("Execução orçamentária · SICONFI / RREO")
    if rreo.empty or dataset_id is None:
        st.info(
            "Nenhum resumo SICONFI encontrado. Gere primeiro um resumo do RREO "
            "a partir de um arquivo coletado."
        )
        return

    selected = _rreo_primary_scope(rreo.loc[rreo["dataset"].eq(dataset_id)])
    if selected.empty:
        st.warning(
            "Este resumo não contém a conta principal RREO2TotalDespesas. "
            "As linhas não foram somadas com códigos alternativos para evitar "
            "duplicidade."
        )
        return
    totals = _rreo_totals(selected)
    metrics = st.columns(2)
    metrics[0].metric(
        "Despesa empenhada acumulada",
        _format_brl(totals.get("Empenhadas acumuladas")),
    )
    metrics[1].metric(
        "Despesa liquidada acumulada",
        _format_brl(totals.get("Liquidadas acumuladas")),
    )
    period = int(selected["bimestre"].iloc[0])
    period_label = (
        "o fechamento anual (6º bimestre)"
        if period == 6
        else f"o {period}º bimestre"
    )
    st.caption(
        f"{dataset_label}. Valores acumulados até {period_label}; "
        "liquidado não significa pago."
    )

    st.markdown("#### Reconciliação dos totais do demonstrativo")
    breakdown = _rreo_budget_breakdown(selected)
    if breakdown.empty:
        st.info("O resumo não contém as três linhas de totalização do Anexo 02.")
    else:
        display_breakdown = breakdown.copy()
        for column in ("Empenhado acumulado", "Liquidado acumulado"):
            if column in display_breakdown:
                display_breakdown[column] = display_breakdown[column].map(_format_brl)
        st.dataframe(display_breakdown, hide_index=True, width="stretch")
        st.caption(
            "A linha III inclui as despesas intraorçamentárias; a linha I não. "
            "A soma é apresentada conforme a estrutura do demonstrativo. "
            "O painel usa RREO2TotalDespesas e não soma a tabela detalhada "
            "RREO2TotalDespesasIntra novamente."
        )

    committed = totals.get("Empenhadas acumuladas")
    liquidated_total = totals.get("Liquidadas acumuladas")
    if committed is not None and liquidated_total is not None:
        indicators = st.columns(2)
        indicators[0].metric(
            "Diferença empenhado − liquidado",
            _format_brl(committed - liquidated_total),
        )
        indicators[1].metric(
            "Liquidado / empenhado",
            _format_percent(liquidated_total / committed * 100 if committed else None),
        )
        st.caption(
            "A diferença entre estágios não equivale a saldo livre nem a valor "
            "pago; representa apenas a diferença entre os acumulados reportados."
        )

    liquidated = selected.loc[
        selected["coluna"].eq("DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)")
    ].copy()
    aggregate_lines = liquidated["conta"].astype("string").str.upper().str.startswith(
        ("DESPESAS (", "TOTAL"), na=False
    )
    liquidated = liquidated.loc[~aggregate_lines]
    liquidated = liquidated.sort_values("valor", ascending=False).head(15)
    if liquidated.empty:
        st.info("Não há linhas de despesa liquidada para detalhar.")
        return

    fig = px.bar(
        liquidated.sort_values("valor"),
        x="valor",
        y="conta",
        orientation="h",
        title="Maiores linhas por despesa liquidada",
        template="plotly_dark",
        color_discrete_sequence=["#e6a84b"],
    )
    fig.update_layout(
        height=560,
        margin=dict(l=12, r=12, t=55, b=12),
        xaxis_title=None,
        yaxis_title=None,
    )
    fig.update_xaxes(tickprefix="R$ ", tickformat=",.0f", separatethousands=True)
    fig.update_traces(hovertemplate="%{y}<br>R$ %{x:,.2f}<extra></extra>")
    st.plotly_chart(fig, width="stretch")
    st.warning(
        "O RREO contém linhas em níveis hierárquicos. O gráfico ordena linhas "
        "individuais; não some estas barras para obter um total."
    )
    details = _rreo_account_details(selected).head(20).copy()
    if not details.empty:
        st.markdown("#### Comparação entre estágios por linha")
        for column in (
            "Empenhado acumulado",
            "Liquidado acumulado",
            "Diferença empenhado - liquidado",
        ):
            if column in details:
                details[column] = details[column].map(_format_brl)
        if "Liquidado / empenhado (%)" in details:
            details["Liquidado / empenhado (%)"] = details[
                "Liquidado / empenhado (%)"
            ].map(_format_percent)
        st.dataframe(details, hide_index=True, width="stretch")
        st.caption(
            "Percentual calculado por linha como liquidado ÷ empenhado. "
            "Linhas de funções e subfunções podem se sobrepor."
        )


def _render_data_quality(
    ceap_audits: dict[int, dict[str, int]],
    ceaps_audits: dict[int, dict[str, int | float]],
    rreo: pd.DataFrame,
) -> None:
    st.subheader("Qualidade, lacunas e validações")
    st.caption(
        "As contagens abaixo descrevem os arquivos locais. Campo vazio não é "
        "convertido automaticamente em zero; divergência ou valor negativo "
        "não prova irregularidade."
    )
    columns = st.columns(2)
    with columns[0]:
        st.markdown("#### Câmara · CEAP")
        if not ceap_audits:
            st.info("Nenhum arquivo bruto CEAP local para auditar.")
        else:
            year = st.selectbox(
                "Ano auditado · CEAP",
                sorted(ceap_audits),
                key="quality_ceap_year",
            )
            audit = ceap_audits[year]
            metrics = st.columns(3)
            metrics[0].metric("Registros", _format_count(audit["registros"]))
            metrics[1].metric(
                "Sem ID de parlamentar",
                _format_count(audit["sem_identificador_parlamentar"]),
            )
            metrics[2].metric(
                "Sem valor de glosa",
                _format_count(audit["sem_vlrGlosa"]),
            )
            metrics = st.columns(3)
            metrics[0].metric(
                "Sem valor de restituição",
                _format_count(audit["sem_vlrRestituicao"]),
            )
            metrics[1].metric(
                "Com valor líquido negativo",
                _format_count(audit["registros_com_vlrLiquido_negativo"]),
            )
            metrics[2].metric(
                "Divergências > R$ 0,01",
                _format_count(
                    audit[
                        "divergencias_documento_menos_glosa_vs_liquido_acima_de_1_centavo"
                    ]
                ),
            )
            st.caption(
                "A divergência compara documento − glosa com o líquido reportado "
                "apenas quando os três campos estão preenchidos. Restituição "
                "não é subtraída novamente."
            )
    with columns[1]:
        st.markdown("#### Senado · CEAPS")
        if not ceaps_audits:
            st.info("Nenhum arquivo bruto CEAPS local para auditar.")
        else:
            year = st.selectbox(
                "Ano auditado · CEAPS",
                sorted(ceaps_audits),
                key="quality_ceaps_year",
            )
            audit = ceaps_audits[year]
            metrics = st.columns(3)
            metrics[0].metric("Registros", _format_count(audit["registros"]))
            metrics[1].metric(
                "Linhas com ID duplicado",
                _format_count(audit["registros_com_id_duplicado"]),
            )
            metrics[2].metric(
                "Sem tipo de despesa",
                _format_count(audit["sem_tipo_despesa"]),
            )
            metrics = st.columns(3)
            metrics[0].metric(
                "Sem valor reembolsado",
                _format_count(audit["sem_valor_reembolsado"]),
            )
            metrics[1].metric(
                "Com valor negativo",
                _format_count(audit["registros_com_valor_negativo"]),
            )
            metrics[2].metric(
                "Sem ID de senador",
                _format_count(audit["sem_identificador_senador"]),
            )
            st.caption(
                "A API CEAPS não tem colunas explícitas de glosa, restituição ou "
                "cancelamento. Valores negativos são preservados para análise."
            )

    st.markdown("#### SICONFI · cobertura dos resumos locais")
    if rreo.empty:
        st.info("Nenhum resumo RREO local para conferir.")
    else:
        reports = (
            rreo.groupby(
                ["arquivo_origem", "ente", "ano", "bimestre", "cod_conta"],
                as_index=False,
            )
            .agg(linhas_resumidas=("conta", "size"), contas=("conta", "nunique"))
            .sort_values(["ano", "ente", "bimestre"])
        )
        reports["relatório"] = reports.apply(
            lambda row: _rreo_label(row), axis=1
        )
        st.dataframe(
            reports[
                [
                    "relatório",
                    "cod_conta",
                    "linhas_resumidas",
                    "contas",
                    "arquivo_origem",
                ]
            ],
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "Este painel mostra os arquivos RREO existentes localmente. A lista "
            "não é um inventário de entregas nacionais e não identifica, por si "
            "só, ausência de declaração ou retificação. Para totais, o painel "
            "usa RREO2TotalDespesas e evita somar a tabela intraorçamentária "
            "detalhada novamente."
        )


def _render_methodology(
    ceap: pd.DataFrame,
    ceaps: pd.DataFrame,
    rreo: pd.DataFrame,
) -> None:
    st.subheader("Cobertura e metodologia")
    coverage = pd.DataFrame(
        [
            {
                "Fonte": "Câmara · CEAP",
                "Exercícios processados": ", ".join(
                    map(str, _available_years(ceap, "numAno"))
                )
                or "—",
                "Medida exibida": "Valor líquido reportado",
            },
            {
                "Fonte": "Senado · CEAPS",
                "Exercícios processados": ", ".join(
                    map(str, _available_years(ceaps, "ANO"))
                )
                or "—",
                "Medida exibida": "Valor reembolsado reportado",
            },
            {
                "Fonte": "SICONFI · RREO",
                "Exercícios processados": ", ".join(
                    map(str, sorted(rreo["ano"].dropna().astype(int).unique()))
                )
                if not rreo.empty
                else "—",
                "Medida exibida": "Empenhado e liquidado acumulados",
            },
        ]
    )
    st.dataframe(coverage, hide_index=True, width="stretch")
    st.markdown(
        """
        - **Não há soma geral:** orçamento municipal, reembolsos da Câmara e
          reembolsos do Senado têm escopos e regras distintos.
        - **CEAP:** mostra o `vlrLiquido` reportado; restituições não são
          subtraídas novamente.
        - **CEAPS:** mostra o valor reembolsado. A fonte não expõe colunas
          explícitas de glosa ou restituição.
        - **SICONFI:** o RREO distingue empenho e liquidação; este painel não
          renomeia liquidação como pagamento.
        - Valores são nominais; ainda não há ajuste pelo IPCA nem cálculo per
          capita. O exercício corrente, quando houver, é parcial.
        - Os gráficos usam CSVs agregados de `data/processed/`. A aba de
          qualidade lê arquivos brutos apenas pelos leitores filtrados do
          projeto; CPF/CNPJ, nomes de fornecedores e documentos não são
          carregados nem exibidos.
        """
    )


def main() -> None:
    st.set_page_config(
        page_title="Despesas públicas e cotas parlamentares",
        page_icon="📊",
        layout="wide",
    )
    st.markdown(
        """
        <style>
        .stApp { background: #0b1220; }
        [data-testid="stHeader"] { background: rgba(11, 18, 32, 0.9); }
        [data-testid="stMetric"] {
            background: #121d30;
            border: 1px solid #25334b;
            padding: 16px;
            border-radius: 12px;
        }
        [data-testid="stMetricLabel"] p { color: #aab8cc; }
        [data-testid="stMetricValue"] { color: #f3f6fb; }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.title("Despesas públicas & cotas parlamentares")
    st.caption(
        "Painel dos resumos e auditorias locais; não representa ainda a "
        "cobertura nacional completa."
    )

    file_signature = _dashboard_file_signature()
    ceap, ceaps, rreo = load_processed_data(file_signature)
    if ceap.empty and ceaps.empty and rreo.empty:
        st.warning(
            "Ainda não há resumos processados. Execute os comandos de resumo "
            "documentados no README e recarregue o painel."
        )
        return
    ceap_audits, ceaps_audits = load_source_audits(file_signature)

    st.sidebar.header("Filtros")
    ceap_years = _available_years(ceap, "numAno")
    ceaps_years = _available_years(ceaps, "ANO")
    ceap_year = (
        st.sidebar.selectbox("Ano · Câmara / CEAP", ceap_years, key="ceap_year")
        if ceap_years
        else None
    )
    ceaps_year = (
        st.sidebar.selectbox("Ano · Senado / CEAPS", ceaps_years, key="ceaps_year")
        if ceaps_years
        else None
    )

    rreo_dataset = None
    rreo_label_by_dataset: dict[str, str] = {}
    if not rreo.empty:
        rreo = rreo.copy()
        rreo["dataset"] = rreo.apply(
            lambda row: f"{int(row['ente'])}|{int(row['ano'])}|{int(row['bimestre'])}",
            axis=1,
        )
        rreo_label_by_dataset = {
            row["dataset"]: _rreo_label(row)
            for _, row in rreo.drop_duplicates("dataset").iterrows()
        }
        rreo_dataset = st.sidebar.selectbox(
            "Relatório · SICONFI / RREO",
            list(rreo_label_by_dataset),
            format_func=rreo_label_by_dataset.get,
            key="rreo_dataset",
        )

    overview, allowances, public_budget, quality, methodology = st.tabs(
        [
            "Visão geral",
            "Cotas parlamentares",
            "Orçamento público",
            "Qualidade dos dados",
            "Metodologia",
        ]
    )
    with overview:
        _render_overview(
            ceap, ceaps, rreo, ceap_year, ceaps_year, rreo_dataset
        )
    with allowances:
        _render_allowances(ceap, ceaps, ceap_year, ceaps_year)
    with public_budget:
        selected_label = (
            rreo_label_by_dataset.get(rreo_dataset) if rreo_dataset else None
        )
        _render_public_budget(rreo, rreo_dataset, selected_label)
    with quality:
        _render_data_quality(ceap_audits, ceaps_audits, rreo)
    with methodology:
        _render_methodology(ceap, ceaps, rreo)


if __name__ == "__main__":
    main()
