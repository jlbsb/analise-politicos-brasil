import unittest
from unittest.mock import Mock, patch

import requests

from analise_politicos_brasil.coleta import (
    _validate_siconfi_page,
    fetch_siconfi_rreo,
)
from analise_politicos_brasil.descritiva import (
    audit_ceap,
    summarize_ceap,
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

    def test_rejects_invalid_bimonthly_period(self):
        with self.assertRaisesRegex(ValueError, "bimestre"):
            fetch_siconfi_rreo(3550308, 2023, period=7)


class DescriptiveSummaryTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
