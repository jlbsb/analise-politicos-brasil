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
CEAPS_COLUMNS = [
    "ID",
    "ANO",
    "MÊS",
    "COD_SENADOR",
    "TIPO_DOCUMENTO",
    "TIPO_DESPESA",
    "DATA",
    "VALOR_REEMBOLSADO",
]
CEAPS_GROUP_COLUMNS = {
    "ANO",
    "MÊS",
    "COD_SENADOR",
    "TIPO_DOCUMENTO",
    "TIPO_DESPESA",
    "DATA",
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


def _parse_ceaps_amount(data: pd.DataFrame) -> pd.DataFrame:
    result = data.copy()
    if "VALOR_REEMBOLSADO" not in result.columns:
        raise ValueError("Coluna monetária obrigatória ausente: VALOR_REEMBOLSADO")

    if pd.api.types.is_numeric_dtype(result["VALOR_REEMBOLSADO"]):
        result["VALOR_REEMBOLSADO"] = pd.to_numeric(
            result["VALOR_REEMBOLSADO"], errors="raise"
        )
        return result

    source = result["VALOR_REEMBOLSADO"].astype("string").str.strip().fillna("")
    valid_format = source.str.fullmatch(
        r"[+-]?(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d+)?"
    )
    invalid = source.ne("") & ~valid_format.fillna(False)
    if invalid.any():
        examples = source[invalid].drop_duplicates().head(3).tolist()
        raise ValueError(f"Valores monetários inválidos em VALOR_REEMBOLSADO: {examples}")

    normalized = source.str.replace(".", "", regex=False).str.replace(
        ",", ".", regex=False
    )
    result["VALOR_REEMBOLSADO"] = pd.to_numeric(
        normalized.mask(source.eq("")), errors="coerce"
    )
    return result


def read_ceaps_csv(path: Path) -> pd.DataFrame:
    """Lê a CEAPS sem carregar fornecedor, CPF/CNPJ ou número de documento."""
    header = pd.read_csv(path, sep=";", encoding="utf-8-sig", nrows=0)
    missing_columns = set(CEAPS_COLUMNS) - set(header.columns)
    if missing_columns:
        raise ValueError(f"Colunas CEAPS ausentes: {sorted(missing_columns)}")

    data = pd.read_csv(
        path,
        sep=";",
        encoding="utf-8-sig",
        dtype="string",
        keep_default_na=False,
        usecols=CEAPS_COLUMNS,
    )
    data = _parse_ceaps_amount(data)
    for column in ("ANO", "MÊS"):
        source = data[column].astype("string").str.strip()
        valid_integer = source.str.fullmatch(r"\d+")
        invalid = source.ne("") & ~valid_integer.fillna(False)
        if invalid.any():
            examples = source[invalid].drop_duplicates().head(3).tolist()
            raise ValueError(f"Valores inválidos em {column}: {examples}")
        data[column] = pd.to_numeric(source.mask(source.eq(""))).astype("Int64")

    invalid_month = data["MÊS"].notna() & ~data["MÊS"].between(1, 12)
    if invalid_month.any():
        examples = data.loc[invalid_month, "MÊS"].drop_duplicates().head(3).tolist()
        raise ValueError(f"Meses inválidos na CEAPS: {examples}")
    return data


def audit_ceaps(data: pd.DataFrame) -> dict[str, int | float]:
    """Audita campos e IDs da CEAPS sem inferir glosas ou restituições."""
    missing_columns = set(CEAPS_COLUMNS) - set(data.columns)
    if missing_columns:
        raise ValueError(f"Colunas CEAPS ausentes: {sorted(missing_columns)}")

    parsed = _parse_ceaps_amount(data)
    record_id = data["ID"].astype("string").str.strip()
    senator_id = data["COD_SENADOR"].astype("string").str.strip()
    nonempty_ids = record_id[record_id.notna() & record_id.ne("")]

    def missing_text_count(column: str) -> int:
        values = data[column].astype("string").str.strip()
        return int((values.isna() | values.eq("")).sum())

    return {
        "registros": len(data),
        "sem_identificador_despesa": int(
            (record_id.isna() | record_id.eq("")).sum()
        ),
        "sem_identificador_senador": int(
            (senator_id.isna() | senator_id.eq("")).sum()
        ),
        "sem_tipo_documento": missing_text_count("TIPO_DOCUMENTO"),
        "sem_data": missing_text_count("DATA"),
        "sem_tipo_despesa": missing_text_count("TIPO_DESPESA"),
        "sem_ano": missing_text_count("ANO"),
        "sem_mes": missing_text_count("MÊS"),
        "sem_valor_reembolsado": int(parsed["VALOR_REEMBOLSADO"].isna().sum()),
        "registros_com_id_duplicado": int(nonempty_ids.duplicated(keep=False).sum()),
        "registros_com_valor_negativo": int(parsed["VALOR_REEMBOLSADO"].lt(0).sum()),
        "total_reembolsado_reportado": float(
            round(parsed["VALOR_REEMBOLSADO"].sum(min_count=1), 2)
        ),
    }


def summarize_ceaps(
    data: pd.DataFrame, by: Sequence[str] = ("ANO", "MÊS")
) -> pd.DataFrame:
    """Resume reembolsos CEAPS reportados sem misturá-los à CEAP da Câmara."""
    if not by:
        raise ValueError("Informe ao menos uma dimensão para agrupar a CEAPS.")
    if len(set(by)) != len(by):
        raise ValueError("As dimensões de agrupamento não podem se repetir.")
    unsupported = set(by) - CEAPS_GROUP_COLUMNS
    if unsupported:
        raise ValueError(f"Dimensão CEAPS não permitida: {sorted(unsupported)}")
    missing = (set(by) | {"VALOR_REEMBOLSADO"}) - set(data.columns)
    if missing:
        raise ValueError(f"Colunas CEAPS ausentes: {sorted(missing)}")

    return (
        data.groupby(list(by), dropna=False, observed=True)
        .agg(
            quantidade_registros=("VALOR_REEMBOLSADO", "size"),
            total_reembolsado_reportado=(
                "VALOR_REEMBOLSADO",
                lambda values: round(float(values.sum(min_count=1)), 2),
            ),
        )
        .reset_index()
    )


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
        "registros_com_vlrLiquido_negativo": int(
            parsed["vlrLiquido"].lt(0).sum()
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
