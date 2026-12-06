import unittest

import pandas as pd

from analise_politicos_brasil.dashboard import (
    _format_brl,
    _monthly_breakdown,
    _rreo_budget_breakdown,
    _rreo_totals,
)


class DashboardFormattingTests(unittest.TestCase):
    def test_formats_brazilian_currency(self):
        self.assertEqual(_format_brl(1234567.89), "R$ 1.234.567,89")

    def test_monthly_breakdown_explains_variation_and_annual_share(self):
        data = pd.DataFrame(
            [
                {
                    "numAno": 2024,
                    "numMes": 1,
                    "quantidade_registros": 2,
                    "total_liquido_reportado": 100.0,
                },
                {
                    "numAno": 2024,
                    "numMes": 2,
                    "quantidade_registros": 3,
                    "total_liquido_reportado": 200.0,
                },
            ]
        )

        monthly = _monthly_breakdown(
            data,
            2024,
            "numAno",
            "numMes",
            "quantidade_registros",
            "total_liquido_reportado",
        )

        self.assertEqual(monthly["Variação mensal"].tolist(), ["—", "100,0%"])
        self.assertEqual(
            monthly["Participação anual"].tolist(),
            ["33,3%", "66,7%"],
        )

    def test_rreo_kpis_use_non_intra_budget_lines_only(self):
        data = pd.DataFrame(
            [
                {
                    "cod_conta": "RREO2TotalDespesas",
                    "conta": "DESPESAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 96_000_000_000.0,
                },
                {
                    "cod_conta": "RREO2TotalDespesas",
                    "conta": "DESPESAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)",
                    "coluna": "DESPESAS LIQUIDADAS ATÉ O BIMESTRE (d)",
                    "valor": 87_000_000_000.0,
                },
                {
                    "cod_conta": "RREO2TotalDespesas",
                    "conta": "TOTAL (III) = (I + II)",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 106_000_000_000.0,
                },
            ]
        )

        totals = _rreo_totals(data)

        self.assertEqual(totals["Empenhadas acumuladas"], 96_000_000_000.0)
        self.assertEqual(totals["Liquidadas acumuladas"], 87_000_000_000.0)

    def test_rreo_breakdown_keeps_intra_and_total_rows_separate(self):
        data = pd.DataFrame(
            [
                {
                    "cod_conta": "RREO2TotalDespesas",
                    "conta": "DESPESAS (EXCETO INTRA-ORÇAMENTÁRIAS) (I)",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 90.0,
                },
                {
                    "cod_conta": "RREO2TotalDespesas",
                    "conta": "DESPESAS (INTRA-ORÇAMENTÁRIAS) (II)",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 10.0,
                },
                {
                    "cod_conta": "RREO2TotalDespesas",
                    "conta": "TOTAL (III) = (I + II)",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 100.0,
                },
                {
                    "cod_conta": "RREO2TotalDespesasIntra",
                    "conta": "DESPESAS (INTRA-ORÇAMENTÁRIAS) (II)",
                    "coluna": "DESPESAS EMPENHADAS ATÉ O BIMESTRE (b)",
                    "valor": 10.0,
                },
            ]
        )

        breakdown = _rreo_budget_breakdown(data).set_index("grupo")

        self.assertEqual(
            breakdown.loc["Fora do intraorçamentário (I)", "Empenhado acumulado"],
            90.0,
        )
        self.assertEqual(
            breakdown.loc["Intraorçamentárias (II)", "Empenhado acumulado"],
            10.0,
        )
        self.assertEqual(
            breakdown.loc["Total (III = I + II)", "Empenhado acumulado"],
            100.0,
        )


if __name__ == "__main__":
    unittest.main()
