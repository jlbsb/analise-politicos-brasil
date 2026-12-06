# Análise de gastos públicos e despesas de agentes políticos no Brasil

Projeto em Python para analisar, em trilhas separadas, a execução orçamentária
dos governos brasileiros e despesas declaradas por parlamentares.

## Escopo e cuidados de interpretação

Não existe uma base única que permita comparar, de forma homogênea, “quanto
cada governante gasta”. As contas de um ente público (União, estado ou
município) não são a mesma coisa que despesas reembolsadas a um parlamentar.
O projeto mantém essas análises separadas:

1. **Governos e execução orçamentária:** SICONFI/STN, com relatórios fiscais
   comparáveis entre entes e séries detalhadas por ente.
2. **Despesas parlamentares individuais:** CEAP da Câmara e, numa etapa
   posterior, CEAPS do Senado. São cotas e reembolsos legislativos, não o gasto
   total do mandato nem o orçamento do Poder Legislativo.

O recorte definido é a série histórica disponível em cada fonte. As séries
terão períodos diferentes e serão apresentadas separadamente; o exercício
corrente será identificado como parcial.

Não inferimos irregularidade a partir de valores altos ou atípicos. Valores
nominais de anos diferentes também não devem ser comparados sem correção
monetária. O dicionário das fontes, limitações e links oficiais está em
[`docs/fontes_dados.md`](docs/fontes_dados.md).

## Fontes principais

| Pergunta | Fonte oficial | Cobertura / observação |
|---|---|---|
| Como os entes executam o orçamento? | [SICONFI / STN](https://apidatalake.tesouro.gov.br/docs/siconfi/) | RREO, inclusive despesa por função e valores empenhados/liquidados; exige consulta por ente e respeita limite de requisições. |
| Quanto foi declarado na cota parlamentar da Câmara? | [Dados Abertos da Câmara — CEAP](https://dadosabertos.camara.leg.br/swagger/api.html) | Arquivos anuais de despesas desde 2008, atualizados diariamente. |
| E os senadores? | [Transparência do Senado — Dados Abertos](https://www12.senado.leg.br/transparencia/dados-abertos-transparencia) | CEAPS é uma fonte distinta; formato e ingestão serão tratados em etapa própria. |
| Como detalhar despesas federais por documento? | [Portal da Transparência — API](https://portaldatransparencia.gov.br/api-de-dados) | Apenas âmbito federal; requer chave de API. Complementa, não substitui, o SICONFI. |

## Preparação

Requer Python 3.10 ou superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## Coleta inicial

Baixe o RREO do 6º bimestre (fechamento anual) para um ente. O exemplo usa São
Paulo (código IBGE 3550308) e o Anexo 02, que detalha despesas:

```powershell
python -m analise_politicos_brasil.cli siconfi-rreo --entity 3550308 --year 2023 --period 6
```

Baixe o arquivo anual da CEAP da Câmara (exemplo: 2024):

```powershell
python -m analise_politicos_brasil.cli camara-ceap --year 2024
```

As respostas são salvas em `data/raw/`. Esse diretório é ignorado pelo Git:
arquivos oficiais podem conter identificadores pessoais e não devem ser
publicados junto com o código.

Gere resumos agregados a partir dos arquivos locais:

```powershell
python -m analise_politicos_brasil.cli resumo-ceap --year 2024 --by numAno,numMes,txtDescricao
python -m analise_politicos_brasil.cli resumo-siconfi-rreo --entity 3550308 --year 2023 --period 6
```

Os resultados vão para `data/processed/`, também ignorado pelo Git. Os resumos
da CEAP não incluem CPF/CNPJ e não calculam “líquido menos restituições”,
porque registros relacionados precisam ser analisados antes de qualquer
compensação.

## Testes

```powershell
python -m unittest discover -s tests
```

## Próximas etapas

- Inventariar a cobertura histórica por fonte, ente e ano; documentar não
  entrega, retificação e diferenças entre União, estados e municípios.
- Expandir ingestão orçamentária nacional respeitando o limite da API SICONFI.
- Ingerir CEAP e CEAPS em tabelas separadas, com validação de glosas,
  restituições, cancelamentos, duplicidades e mudanças de campos.
- Vincular códigos de entes e parlamentares a cadastros históricos, sem usar
  nome como identificador único.
- Construir tabelas e gráficos descritivos, indicadores per capita e séries
  corrigidas pelo IPCA; registrar fonte, data de coleta e transformações.
