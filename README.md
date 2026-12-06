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
   separada, CEAPS do Senado. São cotas e reembolsos legislativos, não o gasto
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
| E os senadores? | [Transparência do Senado — Dados Abertos](https://www12.senado.leg.br/transparencia/dados-abertos-transparencia) | CEAPS em CSV anual desde 2008, via API administrativa; trilha separada da CEAP. |
| Como detalhar despesas federais por documento? | [Portal da Transparência — API](https://portaldatransparencia.gov.br/api-de-dados) | Apenas âmbito federal; requer chave de API. Complementa, não substitui, o SICONFI. |

## Preparação

Requer Python 3.10 ou superior.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## Coleta inicial

Baixe o catálogo nacional de entes do SICONFI. Ele será a dimensão de
referência para a coleta de todos os municípios, estados, Distrito Federal e
União, usando o código IBGE como identificador:

```powershell
python -m analise_politicos_brasil.cli siconfi-entes
```

O catálogo retornado pela API inclui o exercício na própria coluna
`exercicio`; em 6 de dezembro de 2026, a consulta retornou 5.598 entes com
`exercicio=2026`. Isso é um catálogo de referência atual, não uma prova de que
cada ente entregou RREO em todos os anos.
retomável e respeitará o limite da API; por isso, não deve ser executada em
paralelo nem tratada como uma única chamada instantânea.

Para testar um ente individual, baixe o RREO do 6º bimestre (fechamento anual).
O exemplo usa São Paulo (código IBGE 3550308) e o Anexo 02, que detalha
despesas:

```powershell
python -m analise_politicos_brasil.cli siconfi-rreo --entity 3550308 --year 2023 --period 6
```

Baixe o arquivo anual da CEAP da Câmara (exemplo: 2024):

```powershell
python -m analise_politicos_brasil.cli camara-ceap --year 2024
```

Baixe as despesas CEAPS do Senado (exemplo: 2024):

```powershell
python -m analise_politicos_brasil.cli senado-ceaps --year 2024
```

As respostas são salvas em `data/raw/`. Esse diretório é ignorado pelo Git:
arquivos oficiais podem conter identificadores pessoais e não devem ser
publicados junto com o código.

Gere resumos agregados a partir dos arquivos locais:

```powershell
python -m analise_politicos_brasil.cli resumo-ceap --year 2024 --by numAno,numMes,txtDescricao
python -m analise_politicos_brasil.cli resumo-senado-ceaps --year 2024 --by ANO,MÊS,TIPO_DESPESA
python -m analise_politicos_brasil.cli resumo-siconfi-rreo --entity 3550308 --year 2023 --period 6
```

Os resultados vão para `data/processed/`, também ignorado pelo Git. Os resumos
da CEAP não incluem CPF/CNPJ; os da CEAPS excluem fornecedor, CPF/CNPJ e
número de documento. Nenhum deles calcula compensações automáticas: a CEAPS
expõe o valor reembolsado, mas não campos explícitos de glosa ou restituição.

## Dashboard descritivo

Instale as dependências do projeto e gere os resumos agregados das fontes
coletadas. Em seguida, inicie o painel local:

```powershell
python -m pip install -e .
python -m analise_politicos_brasil.cli resumo-ceap --year 2024 --by numAno,numMes,txtDescricao
python -m analise_politicos_brasil.cli resumo-senado-ceaps --year 2024 --by ANO,MÊS,TIPO_DESPESA
python -m analise_politicos_brasil.cli resumo-siconfi-rreo --entity 3550308 --year 2023 --period 6
streamlit run src/analise_politicos_brasil/dashboard.py
```

O dashboard lê os arquivos agregados de `data/processed/` para os gráficos e
mostra CEAP, CEAPS e RREO em seções distintas. A aba de qualidade também
audita os arquivos brutos locais usando leitores que descartam campos de
fornecedores, documentos e identificadores pessoais. As fontes têm conceitos
e períodos diferentes; os valores não são somados entre si. O painel reflete
apenas os resumos locais disponíveis, sem ajuste por IPCA ou cálculo per capita.
Inclui detalhamento mensal com variação e participação anual, categorias,
comparação entre empenho e liquidação, linhas de totalização intraorçamentária
e auditorias de campos ausentes, IDs repetidos e divergências financeiras.

## Testes

```powershell
python -m unittest discover -s tests
```

## Próximas etapas

- Inventariar a cobertura histórica por fonte, ente e ano; documentar não
  entrega, retificação e diferenças entre União, estados e municípios.
- Expandir ingestão orçamentária nacional respeitando o limite da API SICONFI.
- Expandir a auditoria histórica de CEAP e CEAPS para identificar cancelamentos,
  restituições e mudanças de campos sem presumir que os regimes são equivalentes.
- Completar o inventário de cobertura SICONFI por ente, exercício e entrega.
- Vincular códigos de entes e parlamentares a cadastros históricos, sem usar
  nome como identificador único.
- Construir tabelas e gráficos descritivos, indicadores per capita e séries
  corrigidas pelo IPCA; registrar fonte, data de coleta e transformações.
