"""Coletores das fontes oficiais SICONFI/RREO e Câmara/CEAP."""

from __future__ import annotations

import csv
import time
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import requests

SICONFI_BASE_URL = "https://apidatalake.tesouro.gov.br/ords/cdwhprd/siconfi/tt"
SICONFI_ENTES_URL = f"{SICONFI_BASE_URL}/entes"
CEAP_CSV_ZIP_URL = "https://www.camara.leg.br/cotas/Ano-{year}.csv.zip"
SENADO_CEAPS_CSV_URL = (
    "https://adm.senado.gov.br/adm-dadosabertos/"
    "api/v1/senadores/despesas_ceaps/{year}/csv"
)
SICONFI_PAGE_SIZE = 5000
SICONFI_MIN_REQUEST_INTERVAL_SECONDS = 1.05
SENADO_CEAPS_REQUIRED_COLUMNS = {
    "ID",
    "ANO",
    "MÊS",
    "COD_SENADOR",
    "TIPO_DOCUMENTO",
    "TIPO_DESPESA",
    "DATA",
    "VALOR_REEMBOLSADO",
}


def _validate_siconfi_page(payload: Any) -> tuple[list[dict[str, Any]], bool, int, int]:
    if not isinstance(payload, dict) or not isinstance(payload.get("items"), list):
        raise ValueError("Resposta SICONFI inválida: campo 'items' não encontrado.")
    if not isinstance(payload.get("hasMore"), bool):
        raise ValueError("Resposta SICONFI inválida: campo 'hasMore' não encontrado.")

    items = payload["items"]
    if any(not isinstance(item, dict) for item in items):
        raise ValueError("Resposta SICONFI inválida: 'items' contém registros inválidos.")

    offset = payload.get("offset", 0)
    limit = payload.get("limit", SICONFI_PAGE_SIZE)
    if not isinstance(offset, int) or not isinstance(limit, int) or limit < 1:
        raise ValueError("Resposta SICONFI inválida: paginação incorreta.")
    return items, payload["hasMore"], offset, limit


def _fetch_siconfi_pages(
    url: str,
    params: dict[str, Any],
    *,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    rows: list[dict[str, Any]] = []
    own_session = session is None
    client = session or requests.Session()
    offset = 0

    try:
        while True:
            response = client.get(
                url,
                params={**params, "limit": SICONFI_PAGE_SIZE, "offset": offset},
                timeout=60,
            )
            response.raise_for_status()
            page_items, has_more, page_offset, page_limit = _validate_siconfi_page(
                response.json()
            )
            rows.extend(page_items)

            if not has_more:
                break

            next_offset = page_offset + page_limit
            if next_offset <= offset:
                raise ValueError("A API SICONFI não avançou para a próxima página.")
            offset = next_offset
            time.sleep(SICONFI_MIN_REQUEST_INTERVAL_SECONDS)
    finally:
        if own_session:
            client.close()

    return pd.DataFrame.from_records(rows)


def fetch_siconfi_entes(
    *,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """Obtém o catálogo paginado de entes retornado pelo SICONFI.

    O código IBGE é a chave de vínculo; nomes são mantidos apenas como rótulos.
    O exercício efetivo vem na coluna ``exercicio`` da própria resposta da API.
    """
    return _fetch_siconfi_pages(SICONFI_ENTES_URL, {}, session=session)


def fetch_siconfi_rreo(
    entity_id: int,
    year: int,
    period: int = 6,
    *,
    session: requests.Session | None = None,
) -> pd.DataFrame:
    """Obtém o Anexo 02 do RREO para um ente e bimestre, seguindo a paginação."""
    if entity_id <= 0:
        raise ValueError("O código IBGE do ente deve ser positivo.")
    if year < 2000:
        raise ValueError("O exercício informado não é válido.")
    if period not in range(1, 7):
        raise ValueError("O bimestre deve estar entre 1 e 6.")

    params = {
        "an_exercicio": year,
        "nr_periodo": period,
        "co_tipo_demonstrativo": "RREO",
        "no_anexo": "RREO-Anexo 02",
        "id_ente": entity_id,
    }
    return _fetch_siconfi_pages(f"{SICONFI_BASE_URL}/rreo", params, session=session)


def download_camara_ceap(year: int, output_dir: Path) -> Path:
    """Baixa e valida o arquivo CSV anual da CEAP, mantendo-o compactado."""
    if year < 2008:
        raise ValueError("Os arquivos anuais da CEAP estão disponíveis desde 2008.")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"ceap_{year}.csv.zip"
    partial_path = output_path.with_suffix(output_path.suffix + ".part")
    complete = False

    try:
        with requests.get(
            CEAP_CSV_ZIP_URL.format(year=year),
            stream=True,
            timeout=(30, 180),
        ) as response:
            response.raise_for_status()
            with partial_path.open("wb") as output_file:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        output_file.write(chunk)

        if not zipfile.is_zipfile(partial_path):
            raise ValueError(f"O arquivo baixado para {year} não é um ZIP válido.")

        with zipfile.ZipFile(partial_path) as archive:
            if not any(name.lower().endswith(".csv") for name in archive.namelist()):
                raise ValueError(f"O ZIP da CEAP de {year} não contém arquivo CSV.")

        partial_path.replace(output_path)
        complete = True
        return output_path
    finally:
        if not complete:
            partial_path.unlink(missing_ok=True)


def download_senado_ceaps(year: int, output_dir: Path) -> Path:
    """Baixa e valida o CSV anual da CEAPS, mantendo-o apenas em dados brutos."""
    if year < 2008:
        raise ValueError("A API CEAPS não disponibiliza arquivos anteriores a 2008.")

    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"ceaps_{year}.csv"
    partial_path = output_path.with_suffix(output_path.suffix + ".part")
    complete = False

    try:
        with requests.get(
            SENADO_CEAPS_CSV_URL.format(year=year),
            stream=True,
            timeout=(30, 180),
        ) as response:
            response.raise_for_status()
            with partial_path.open("wb") as output_file:
                for chunk in response.iter_content(chunk_size=1024 * 1024):
                    if chunk:
                        output_file.write(chunk)

        with partial_path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.reader(source, delimiter=";")
            try:
                header = next(reader)
            except StopIteration as error:
                raise ValueError(f"O CSV da CEAPS de {year} está vazio.") from error
            missing_columns = SENADO_CEAPS_REQUIRED_COLUMNS - set(header)
            if missing_columns:
                raise ValueError(
                    f"Esquema inesperado no CSV da CEAPS de {year}; "
                    f"colunas ausentes: {sorted(missing_columns)}"
                )
            if next(reader, None) is None:
                raise ValueError(f"O CSV da CEAPS de {year} não contém registros.")

        partial_path.replace(output_path)
        complete = True
        return output_path
    finally:
        if not complete:
            partial_path.unlink(missing_ok=True)
