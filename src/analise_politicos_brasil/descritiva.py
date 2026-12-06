"""Leitura e agregações iniciais sem misturar universos de despesa."""

from __future__ import annotations

from pathlib import Path
from typing import Sequence

import pandas as pd

CEAP_COLUMNS = [
    "ideCadastro",
    "sgUF",
    "sgPartido",
    "codLegislatura",
    "txtDescricao",
    "vlrDocumento",
    "vlrGlosa",
    "vlrLiquido",
    "vlrRestituicao",
    "numAno",
    "numMes",
]
CEAP_MONEY_COLUMNS = [
    "vlrDocumento",
    "vlrGlosa",
    "vlrLiquido",
    "vlrRestituicao",
]
CEAP_GROUP_COLUMNS = {
    "ideCadastro",
    "sgUF",
    "sgPartido",
    "codLegislatura",
    "txtDescricao",
    "numAno",
    "numMes",
}
RREO_EXECUTION_COLUMNS = {
    "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
    "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)",
}


def _parse_money_columns(data: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    result = data.copy()
    for column in columns:
        if column not in result.columns:
            raise ValueError(f"Coluna monetária obrigatória ausente: {column}")
        source = result[column].astype("string")
        parsed = pd.to_numeric(source, errors="coerce")
        invalid = source.notna() & source.str.strip().ne("") & parsed.isna()
        if invalid.any():
            examples = source[invalid].drop_duplicates().head(3).tolist()
            raise ValueError(f"Valores monetários inválidos em {column}: {examples}")
        result[column] = parsed
    return result


def read_ceap_archive(path: Path) -> pd.DataFrame:
    """Lê a CEAP sem carregar CPF/CNPJ, fornecedor ou documento fiscal."""
    data = pd.read_csv(
        path,
        compression="zip",
        sep=";",
        encoding="utf-8-sig",
        dtype="string",
        keep_default_na=False,
        usecols=CEAP_COLUMNS,
    )
    return _parse_money_columns(data, CEAP_MONEY_COLUMNS)


def audit_ceap(data: pd.DataFrame) -> dict[str, int]:
    """Conta ausências e divergências da identidade monetária documentada."""
    required = {"ideCadastro", *CEAP_MONEY_COLUMNS}
    missing_columns = required - set(data.columns)
    if missing_columns:
        raise ValueError(f"Colunas CEAP ausentes: {sorted(missing_columns)}")

    parsed = _parse_money_columns(data, CEAP_MONEY_COLUMNS)
    amount_complete = parsed[
        ["vlrDocumento", "vlrGlosa", "vlrLiquido"]
    ].notna().all(axis=1)
    difference = (
        parsed.loc[amount_complete, "vlrDocumento"]
        - parsed.loc[amount_complete, "vlrGlosa"]
        - parsed.loc[amount_complete, "vlrLiquido"]
    ).abs().round(2)
    identity = data["ideCadastro"].astype("string")

    return {
        "registros": len(data),
        "sem_identificador_parlamentar": int(
            (identity.isna() | identity.str.strip().eq("")).sum()
        ),
        **{
            f"sem_{column}": int(parsed[column].isna().sum())
            for column in CEAP_MONEY_COLUMNS
        },
        "comparaveis_documento_menos_glosa": int(amount_complete.sum()),
        "divergencias_documento_menos_glosa_vs_liquido_acima_de_1_centavo": int(
            difference.gt(0.01).sum()
        ),
    }


def summarize_ceap(
    data: pd.DataFrame, by: Sequence[str] = ("numAno", "numMes")
) -> pd.DataFrame:
    """Resume registros reportados, sem subtrair restituições ou deduplicar."""
    if not by:
        raise ValueError("Informe ao menos uma dimensão para agrupar a CEAP.")
    if len(set(by)) != len(by):
        raise ValueError("As dimensões de agrupamento não podem se repetir.")
    unsupported = set(by) - CEAP_GROUP_COLUMNS
    if unsupported:
        raise ValueError(f"Dimensão CEAP não permitida: {sorted(unsupported)}")
    missing = (set(by) | set(CEAP_MONEY_COLUMNS)) - set(data.columns)
    if missing:
        raise ValueError(f"Colunas CEAP ausentes: {sorted(missing)}")

    return (
        data.groupby(list(by), dropna=False, observed=True)
        .agg(
            quantidade_registros=("vlrLiquido", "size"),
            total_documentos=("vlrDocumento", "sum"),
            total_glosas=("vlrGlosa", "sum"),
            total_liquido_reportado=("vlrLiquido", "sum"),
            total_restituicoes_reportadas=("vlrRestituicao", "sum"),
        )
        .reset_index()
    )


def summarize_rreo_execution(data: pd.DataFrame) -> pd.DataFrame:
    """Resume valores por conta e estágio, sem somar linhas hierárquicas."""
    required = {"cod_conta", "conta", "coluna", "valor"}
    missing = required - set(data.columns)
    if missing:
        raise ValueError(f"Colunas RREO ausentes: {sorted(missing)}")

    selected = data[data["coluna"].isin(RREO_EXECUTION_COLUMNS)].copy()
    selected["valor"] = pd.to_numeric(selected["valor"], errors="coerce")
    if selected["valor"].isna().any():
        raise ValueError("O RREO contém valores inválidos nas colunas de execução.")

    return (
        selected.groupby(
            ["cod_conta", "conta", "coluna"], dropna=False, observed=True
        )["valor"]
        .sum()
        .reset_index()
    )
