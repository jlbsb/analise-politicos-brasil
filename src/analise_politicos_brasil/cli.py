"""Interface de linha de comando para coletar amostras das fontes oficiais."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from analise_politicos_brasil.coleta import (
    download_camara_ceap,
    download_senado_ceaps,
    fetch_siconfi_entes,
    fetch_siconfi_rreo,
)
from analise_politicos_brasil.descritiva import (
    audit_ceap,
    audit_ceaps,
    read_ceap_archive,
    read_ceaps_csv,
    summarize_ceap,
    summarize_ceaps,
    summarize_rreo_execution,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"


def main() -> None:
    parser = argparse.ArgumentParser(description="Coleta dados oficiais para análise.")
    commands = parser.add_subparsers(dest="command", required=True)

    rreo = commands.add_parser("siconfi-rreo", help="Baixa o Anexo 02 do RREO.")
    rreo.add_argument("--entity", type=int, required=True, help="Código IBGE do ente.")
    rreo.add_argument("--year", type=int, required=True, help="Exercício do relatório.")
    rreo.add_argument(
        "--period",
        type=int,
        default=6,
        choices=range(1, 7),
        help="Bimestre (1 a 6); o 6º é o fechamento anual.",
    )

    entities = commands.add_parser(
        "siconfi-entes", help="Baixa o catálogo paginado de entes do SICONFI."
    )

    ceap = commands.add_parser("camara-ceap", help="Baixa o CSV anual da CEAP.")
    ceap.add_argument("--year", type=int, required=True, help="Ano do arquivo.")

    ceaps = commands.add_parser(
        "senado-ceaps", help="Baixa o CSV anual da CEAPS do Senado."
    )
    ceaps.add_argument("--year", type=int, required=True, help="Ano do arquivo.")

    ceap_summary = commands.add_parser(
        "resumo-ceap", help="Gera um resumo agregado de arquivo CEAP local."
    )
    ceap_summary.add_argument("--year", type=int, required=True, help="Ano do arquivo.")
    ceap_summary.add_argument(
        "--by",
        default="numAno,numMes",
        help="Colunas de agrupamento separadas por vírgula.",
    )

    ceaps_summary = commands.add_parser(
        "resumo-senado-ceaps",
        help="Audita e resume um arquivo CEAPS local sem dados de fornecedores.",
    )
    ceaps_summary.add_argument("--year", type=int, required=True, help="Ano do arquivo.")
    ceaps_summary.add_argument(
        "--by",
        default="ANO,MÊS",
        help="Colunas de agrupamento separadas por vírgula.",
    )

    rreo_summary = commands.add_parser(
        "resumo-siconfi-rreo", help="Gera resumo de arquivo RREO local."
    )
    rreo_summary.add_argument("--entity", type=int, required=True, help="Código IBGE.")
    rreo_summary.add_argument("--year", type=int, required=True, help="Exercício.")
    rreo_summary.add_argument(
        "--period", type=int, default=6, choices=range(1, 7), help="Bimestre."
    )

    args = parser.parse_args()

    if args.command == "siconfi-rreo":
        data = fetch_siconfi_rreo(args.entity, args.year, args.period)
        output_dir = RAW_DATA_DIR / "siconfi"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = (
            output_dir
            / f"rreo_{args.entity}_{args.year}_bimestre_{args.period}_anexo_02.csv"
        )
        data.to_csv(output_path, index=False, encoding="utf-8-sig")
        print(f"{len(data)} registros salvos em {output_path}")
    elif args.command == "siconfi-entes":
        data = fetch_siconfi_entes()
        output_dir = RAW_DATA_DIR / "siconfi"
        output_dir.mkdir(parents=True, exist_ok=True)
        exercise_values = data.get("exercicio", pd.Series(dtype="Int64")).dropna().unique()
        suffix = str(exercise_values[0]) if len(exercise_values) == 1 else "catalogo"
        output_path = output_dir / f"entes_{suffix}.csv"
        data.to_csv(output_path, index=False, encoding="utf-8-sig")
        print(f"{len(data)} entes salvos em {output_path}")
    elif args.command == "camara-ceap":
        output_path = download_camara_ceap(args.year, RAW_DATA_DIR / "camara")
        print(f"Arquivo salvo em {output_path}")
    elif args.command == "senado-ceaps":
        output_path = download_senado_ceaps(args.year, RAW_DATA_DIR / "senado")
        print(f"Arquivo salvo em {output_path}")
    elif args.command == "resumo-ceap":
        source_path = RAW_DATA_DIR / "camara" / f"ceap_{args.year}.csv.zip"
        data = read_ceap_archive(source_path)
        print(f"Auditoria CEAP: {audit_ceap(data)}")
        dimensions = tuple(column.strip() for column in args.by.split(","))
        summary = summarize_ceap(data, by=dimensions)
        output_dir = PROJECT_ROOT / "data" / "processed" / "camara"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"ceap_{args.year}_resumo.csv"
        summary.to_csv(output_path, index=False, encoding="utf-8-sig")
        print(f"{len(summary)} grupos salvos em {output_path}")
    elif args.command == "resumo-senado-ceaps":
        source_path = RAW_DATA_DIR / "senado" / f"ceaps_{args.year}.csv"
        data = read_ceaps_csv(source_path)
        print(f"Auditoria CEAPS: {audit_ceaps(data)}")
        dimensions = tuple(column.strip() for column in args.by.split(","))
        summary = summarize_ceaps(data, by=dimensions)
        output_dir = PROJECT_ROOT / "data" / "processed" / "senado"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / f"ceaps_{args.year}_resumo.csv"
        summary.to_csv(output_path, index=False, encoding="utf-8-sig")
        print(f"{len(summary)} grupos salvos em {output_path}")
    elif args.command == "resumo-siconfi-rreo":
        source_path = (
            RAW_DATA_DIR
            / "siconfi"
            / f"rreo_{args.entity}_{args.year}_bimestre_{args.period}_anexo_02.csv"
        )
        data = pd.read_csv(source_path, encoding="utf-8-sig")
        summary = summarize_rreo_execution(data)
        output_dir = PROJECT_ROOT / "data" / "processed" / "siconfi"
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = (
            output_dir
            / f"rreo_{args.entity}_{args.year}_bimestre_{args.period}_resumo.csv"
        )
        summary.to_csv(output_path, index=False, encoding="utf-8-sig")
        print(f"{len(summary)} contas resumidas salvas em {output_path}")


if __name__ == "__main__":
    main()
