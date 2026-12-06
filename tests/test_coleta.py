import csv
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import requests

from analise_politicos_brasil.coleta import (
    _validate_siconfi_page,
    download_senado_ceaps,
    fetch_siconfi_entes,
    fetch_siconfi_rreo,
)
from analise_politicos_brasil.descritiva import (
    audit_ceap,
    audit_ceaps,
    read_ceaps_csv,
    summarize_ceap,
    summarize_ceaps,
    summarize_rreo_execution,
)


class SiconfiPageTests(unittest.TestCase):
    def test_validate_page_returns_rows_and_pagination(self):
        rows, has_more, offset, limit = _validate_siconfi_page(
            {
                "items": [{"valor": 10}],
                "hasMore": True,
                "offset": 5000,
                "limit": 5000,
            }
        )

        self.assertEqual(rows, [{"valor": 10}])
        self.assertTrue(has_more)
        self.assertEqual((offset, limit), (5000, 5000))

    def test_rejects_malformed_response(self):
        with self.assertRaisesRegex(ValueError, "items"):
            _validate_siconfi_page({"hasMore": False})

    def test_fetch_follows_next_page(self):
        session = Mock(spec=requests.Session)
        session.get.side_effect = [
            Mock(
                json=lambda: {
                    "items": [{"valor": 1}],
                    "hasMore": True,
                    "offset": 0,
                    "limit": 5000,
                },
                raise_for_status=Mock(),
            ),
            Mock(
                json=lambda: {
                    "items": [{"valor": 2}],
                    "hasMore": False,
                    "offset": 5000,
                    "limit": 5000,
                },
                raise_for_status=Mock(),
            ),
        ]

        with patch("analise_politicos_brasil.coleta.time.sleep"):
            result = fetch_siconfi_rreo(3550308, 2023, session=session)

        self.assertEqual(result["valor"].tolist(), [1, 2])
        self.assertEqual(session.get.call_count, 2)

    def test_fetches_all_paginated_siconfi_entities(self):
        session = Mock(spec=requests.Session)
        session.get.side_effect = [
            Mock(
                json=lambda: {
                    "items": [{"cod_ibge": 1, "ente": "A"}],
                    "hasMore": True,
                    "offset": 0,
                    "limit": 5000,
                },
                raise_for_status=Mock(),
            ),
            Mock(
                json=lambda: {
                    "items": [{"cod_ibge": 2, "ente": "B"}],
                    "hasMore": False,
                    "offset": 5000,
                    "limit": 5000,
                },
                raise_for_status=Mock(),
            ),
        ]

        with patch("analise_politicos_brasil.coleta.time.sleep"):
            result = fetch_siconfi_entes(2024, session=session)

        self.assertEqual(result["cod_ibge"].tolist(), [1, 2])
        self.assertEqual(session.get.call_count, 2)
        first_params = session.get.call_args_list[0].kwargs["params"]
        self.assertEqual(first_params["exercicio"], 2024)

    def test_rejects_invalid_entity_catalog_exercise(self):
        with self.assertRaisesRegex(ValueError, "exercício"):
            fetch_siconfi_entes(1999)

    def test_ceap_audit_flags_amount_mismatches_and_missing_ids(self):
        import pandas as pd

        data = pd.DataFrame(
            [
                {
                    "ideCadastro": "",
                    "vlrDocumento": 100.0,
                    "vlrGlosa": 10.0,
                    "vlrLiquido": 80.0,
                    "vlrRestituicao": None,
                },
                {
                    "ideCadastro": "123",
                    "vlrDocumento": 50.0,
                    "vlrGlosa": 0.0,
                    "vlrLiquido": 50.0,
                    "vlrRestituicao": None,
                },
            ]
        )

        result = audit_ceap(data)

        self.assertEqual(result["sem_identificador_parlamentar"], 1)
        self.assertEqual(
            result[
                "divergencias_documento_menos_glosa_vs_liquido_acima_de_1_centavo"
            ],
            1,
        )

    def test_ceap_keeps_reported_refunds_separate(self):
        import pandas as pd

        data = pd.DataFrame(
            [
                {
                    "numAno": "2024",
                    "numMes": "1",
                    "vlrDocumento": 100.0,
                    "vlrGlosa": 10.0,
                    "vlrLiquido": 90.0,
                    "vlrRestituicao": 5.0,
                }
            ]
        )

        result = summarize_ceap(data)

        self.assertEqual(result.loc[0, "total_liquido_reportado"], 90.0)
        self.assertEqual(result.loc[0, "total_restituicoes_reportadas"], 5.0)

    def test_rreo_keeps_execution_stages_as_separate_rows(self):
        import pandas as pd

        data = pd.DataFrame(
            [
                {
                    "cod_conta": "A",
                    "conta": "Função",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 100.0,
                },
                {
                    "cod_conta": "A",
                    "conta": "Função",
                    "coluna": "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)",
                    "valor": 80.0,
                },
            ]
        )

        result = summarize_rreo_execution(data)

        self.assertEqual(result["valor"].tolist(), [100.0, 80.0])

    def test_ceap_rejects_supplier_identifiers_as_grouping(self):
        import pandas as pd

        with self.assertRaisesRegex(ValueError, "não permitida"):
            summarize_ceap(pd.DataFrame(), by=("txtCNPJCPF",))

    def test_ceaps_reader_excludes_supplier_and_document_data(self):
        headers = [
            "ID",
            "TIPO_DOCUMENTO",
            "ANO",
            "MÊS",
            "COD_SENADOR",
            "NOME_SENADOR",
            "TIPO_DESPESA",
            "CPF_CNPJ_FORNECEDOR",
            "NOME_FORNECEDOR",
            "DOCUMENTO",
            "DATA",
            "DETALHAMENTO",
            "VALOR_REEMBOLSADO",
        ]
        rows = [
            [
                "1",
                "Nota Fiscal",
                "2024",
                "1",
                "123",
                "Senador",
                "Passagens",
                "111",
                "Fornecedor",
                "NF1",
                "2024-01-02",
                "Detalhe",
                "1.234,56",
            ],
            [
                "1",
                "Nota Fiscal",
                "2024",
                "10",
                "123",
                "Senador",
                "Passagens",
                "111",
                "Fornecedor",
                "NF1",
                "2024-10-02",
                "Detalhe",
                "2,00",
            ],
            [
                "2",
                "Recibo",
                "2024",
                "2",
                "456",
                "Senadora",
                "Serviços",
                "222",
                "Outro",
                "NF2",
                "2024-02-03",
                "Detalhe",
                "-5,00",
            ],
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "ceaps.csv"
            output = io.StringIO()
            writer = csv.writer(output, delimiter=";")
            writer.writerow(headers)
            writer.writerows(rows)
            path.write_text(output.getvalue(), encoding="utf-8-sig")

            data = read_ceaps_csv(path)

        self.assertNotIn("CPF_CNPJ_FORNECEDOR", data.columns)
        self.assertNotIn("DOCUMENTO", data.columns)
        self.assertEqual(len(data), 3)
        self.assertEqual(
            summarize_ceaps(data)["MÊS"].tolist(),
            [1, 2, 10],
        )
        self.assertEqual(data["VALOR_REEMBOLSADO"].tolist(), [1234.56, 2.0, -5.0])
        audit = audit_ceaps(data)
        self.assertEqual(audit["registros_com_id_duplicado"], 2)
        self.assertEqual(audit["registros_com_valor_negativo"], 1)
        summary = summarize_ceaps(data, by=("COD_SENADOR",))
        self.assertEqual(summary["total_reembolsado_reportado"].sum(), 1231.56)

    def test_ceaps_reader_rejects_unexpected_currency_format(self):
        headers = [
            "ID",
            "TIPO_DOCUMENTO",
            "ANO",
            "MÊS",
            "COD_SENADOR",
            "TIPO_DESPESA",
            "DATA",
            "VALOR_REEMBOLSADO",
        ]
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "ceaps.csv"
            path.write_text(
                ";".join(headers) + "\n"
                "1;Nota;2024;1;123;Serviços;2024-01-02;not-a-number\n",
                encoding="utf-8-sig",
            )

            with self.assertRaisesRegex(ValueError, "Valores monetários inválidos"):
                read_ceaps_csv(path)


class SenadoCeapsDownloadTests(unittest.TestCase):
    def test_download_validates_csv_schema_and_saves_file(self):
        csv_content = (
            "ID;TIPO_DOCUMENTO;ANO;MÊS;COD_SENADOR;TIPO_DESPESA;DATA;"
            "VALOR_REEMBOLSADO\n"
            "1;Nota Fiscal;2024;1;123;Serviços;2024-01-02;10,00\n"
        ).encode("utf-8")
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.iter_content.return_value = [csv_content]

        with tempfile.TemporaryDirectory() as temporary_directory:
            with patch(
                "analise_politicos_brasil.coleta.requests.get",
                return_value=response,
            ) as get:
                path = download_senado_ceaps(2024, Path(temporary_directory))

            self.assertEqual(path.name, "ceaps_2024.csv")
            self.assertTrue(path.exists())
            self.assertIn("/despesas_ceaps/2024/csv", get.call_args.args[0])

    def test_download_rejects_schema_change_and_removes_partial_file(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.iter_content.return_value = [
            b"ID;ANO\n1;2024\n"
        ]

        with tempfile.TemporaryDirectory() as temporary_directory:
            output_path = Path(temporary_directory) / "ceaps_2024.csv"
            with patch(
                "analise_politicos_brasil.coleta.requests.get",
                return_value=response,
            ):
                with self.assertRaisesRegex(ValueError, "colunas ausentes"):
                    download_senado_ceaps(2024, Path(temporary_directory))

            self.assertFalse(output_path.exists())
            self.assertFalse(output_path.with_suffix(".csv.part").exists())

    def test_download_rejects_year_before_available_history(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            with self.assertRaisesRegex(ValueError, "anteriores a 2008"):
                download_senado_ceaps(2007, Path(temporary_directory))


if __name__ == "__main__":
    unittest.main()
