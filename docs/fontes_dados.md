# Fontes de dados e metodologia

Pesquisa inicial de fontes oficiais para a análise. A seleção de fonte
depende do que chamamos de “gasto”: orçamento executado por um governo,
despesa de um órgão, reembolso parlamentar ou gasto eleitoral são conceitos
distintos.

## 1. Execução orçamentária dos governos: SICONFI / Tesouro Nacional

- [Documentação da API SICONFI](https://apidatalake.tesouro.gov.br/docs/siconfi/)
- [Especificação OpenAPI](https://apidatalake.tesouro.gov.br/docs/siconfi.yaml)
- [Cadastro de entes](https://apidatalake.tesouro.gov.br/ords/cdwhprd/siconfi/tt/entes)
- [SICONFI — portal de consultas](https://siconfi.tesouro.gov.br/)

O **Relatório Resumido da Execução Orçamentária (RREO)** cobre municípios,
estados/DF e União. O endpoint `rreo` recebe exercício, bimestre, tipo de
demonstrativo e código IBGE do ente; o Anexo 02 organiza despesas por função e
subfunção. Entre as colunas há dotação inicial/atualizada e despesas
empenhadas/liquidadas até o bimestre. O RREO consultado não fornece valor pago
para essas linhas: não renomear “liquidado” como “pago”.

O 6º bimestre é a referência de fechamento anual para os valores acumulados,
mas a análise deve validar entrega, retificações e cobertura de cada ente. A
API retorna JSON paginado, com até 5.000 registros por página, e sua
documentação recomenda **no máximo uma requisição por segundo**. A coleta
nacional precisa ser agendada e retomável; não disparar chamadas paralelas.
A primeira etapa operacional é salvar o catálogo paginado de entes:

```powershell
python -m analise_politicos_brasil.cli siconfi-entes
```

Esse catálogo é a dimensão de referência da coleta nacional. O código IBGE é a
chave de vínculo; nome, UF, esfera e população são atributos descritivos que
precisam ser preservados junto do exercício retornado pela API. A consulta
realizada em 6 de dezembro de 2026 retornou 5.598 entes com `exercicio=2026`.
Isso não comprova entrega de RREO para todos os anos ou todos os entes.

A ingestão do RREO será feita depois por combinações ente/ano/bimestre, com
estado de execução e falhas por combinação, para que a ausência de uma entrega
não seja confundida com zero.

Em uma sondagem do município de São Paulo, foram encontrados registros de
2015, 2016 e 2025, mas não nos exercícios 2000, 2005, 2010, 2013 e 2014.
Isso não define o primeiro ano nacional: a cobertura efetiva deve ser
inventariada por ente, exercício e entrega antes de calcular indicadores.

O **RGF** é adequado a indicadores fiscais e limites legais, não é uma base
transacional de todas as despesas. A **DCA** é uma declaração contábil anual e
complementa a análise, mas não deve ser apresentada como execução
orçamentária detalhada. Para despesa por função, usar o RREO adequado e
preservar suas categorias e metadados.

## 2. Despesas parlamentares da Câmara: CEAP

- [Dados Abertos da Câmara — arquivos e API](https://dadosabertos.camara.leg.br/swagger/api.html)
- [Dicionário oficial de campos CEAP](https://dadosabertos.camara.leg.br/howtouse/2023-12-26-dados-ceap.html)
- [Arquivo anual CSV compactado](https://www.camara.leg.br/cotas/Ano-2024.csv.zip) (substituir o ano)

Há arquivos anuais desde 2008, em atualização diária. O CSV é UTF-8, separado
por ponto e vírgula e vem dentro de ZIP. Campos úteis incluem `ideCadastro`,
`codLegislatura`, `numSubCota`, `datEmissao`, `vlrDocumento`, `vlrGlosa`,
`vlrLiquido`, `vlrRestituicao` e `urlDocumento`.
O arquivo do exercício corrente também pode estar disponível, mas não cobre o
ano completo; apresentá-lo separadamente como parcial/provisório.

`vlrLiquido` já representa documento menos glosa; restituições e documentos
relacionados exigem tratamento explícito. Existem valores negativos legítimos,
por exemplo compensações de passagens. Nomes de partido podem refletir a
filiação mais recente no ano, e grupos/lideranças podem aparecer sem identidade
de deputado. Preservar os identificadores e a descrição original, não inferir
identidade somente pelo nome e não classificar automaticamente anomalias como
fraude.

Na validação exploratória do arquivo de 2024, 286 registros com os três valores
disponíveis não satisfizeram a igualdade documentada
`vlrDocumento - vlrGlosa = vlrLiquido` ao centavo; 278 diferiram em mais de um
centavo após arredondamento monetário. Isso fica registrado como sinal para
investigação, não como erro corrigido ou valor recalculado; glosas em branco e
diferenças entre documento, reembolso e restituição também precisam ser
examinadas antes de definir indicadores finais.

## 3. Despesas parlamentares do Senado: CEAPS

- [Portal de Dados Abertos da Transparência do Senado](https://www12.senado.leg.br/transparencia/dados-abertos-transparencia)
- [OpenAPI dos Dados Abertos Administrativos](https://adm.senado.gov.br/adm-dadosabertos/v3/api-docs)
- [CSV anual CEAPS 2024](https://adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/2024/csv) (substituir o ano)

A CEAPS é a fonte oficial para despesas cobertas pela cota de exercício da
atividade parlamentar de senadores. É uma base e um regime distintos da CEAP
da Câmara. A API administrativa pública, sem autenticação, retorna CSV anual
no endpoint `/api/v1/senadores/despesas_ceaps/{ano}/csv`. Em uma verificação,
houve respostas com registros para 2008, 2010, 2015, 2020, 2024 e 2026; 2007
retornou 404. Isso não substitui um inventário de todos os anos, e o exercício
corrente deve ser tratado como parcial.

O esquema consultado inclui ID da despesa, código do senador, ano/mês, tipo
de documento e despesa, data e `VALOR_REEMBOLSADO`. Há também nome do senador,
CPF/CNPJ e nome de fornecedor, número de documento e detalhamento. O leitor
do projeto seleciona apenas campos necessários à análise, excluindo os dados
de fornecedor, documentos e nomes; os CSVs brutos continuam locais e
ignorados pelo Git. O código do senador, não o nome, é a dimensão de vínculo.

O endpoint não expõe colunas explícitas de glosa, restituição ou cancelamento.
Não subtrair valores nem inferir cancelamentos com base apenas no tipo de
documento. A auditoria identifica IDs duplicados, campos ausentes e valores
negativos para investigação. A estrutura das colunas foi estável nos anos
amostrados, mas em 2008 tipo de documento e data estavam vazios em todos os
registros consultados; também foram encontrados valores ausentes em tipo de
despesa em 2024 e 2026. A cobertura e qualidade devem ser avaliadas por ano,
sem preencher lacunas automaticamente.

## 4. Detalhamento federal: Portal da Transparência

- [API de Dados do Portal da Transparência](https://portaldatransparencia.gov.br/api-de-dados)
- [Documentação e credenciamento](https://portaldatransparencia.gov.br/api-de-dados)

A API oferece dados detalhados de despesas federais e requer chave de acesso.
É útil para perguntas sobre órgãos, favorecidos e documentos da União; não
representa os gastos de estados e municípios e não deve ser somada ao SICONFI
sem identificar sobreposição de conceitos, estágio da despesa e cobertura.

## 5. Dados complementares

- [IBGE — Cidades e Estados](https://www.ibge.gov.br/cidades-e-estados): códigos
  territoriais e denominadores populacionais. Usar população do mesmo ano ou
  a estimativa oficialmente disponível e declarar qual foi adotada.
- [TSE — Dados Abertos](https://dadosabertos.tse.jus.br/): prestação de contas
  de campanhas. São gastos eleitorais, não gastos do governo nem reembolsos
  parlamentares; manter fora das tabelas de execução pública.
- Portais de transparência estaduais e municipais: podem detalhar empenhos,
  liquidações, pagamentos e favorecidos em nível local, mas formatos e
  definições variam. Tratar como análises locais, não como extensão
  automaticamente comparável da série nacional.

## Comparabilidade e tratamento

- Manter tabelas separadas para RREO, CEAP e CEAPS, com uma tabela de
  metadados de fonte e coleta. Não somar nem comparar diretamente esses
  universos.
- Para RREO, distinguir fluxo do bimestre de acumulado até o bimestre e
  comparar a mesma coluna/anexo e período. Validar retificações e dados
  ausentes antes de ranquear entes.
- Para CEAP/CEAPS, separar valor bruto, glosa, líquido e restituição; preservar
  cancelamentos e valores negativos justificados. Investigar registros
  associados ao mesmo documento antes de deduplicar.
- Manter valores nominais originais. Para comparar poder de compra no tempo,
  aplicar IPCA oficial e registrar série, mês de referência e método de
  atualização. Apresentar análises per capita separadamente das análises
  totais.
- Armazenar dados brutos localmente, com fonte, data de download e hash.
  Remover CPF e outros identificadores pessoais de tabelas derivadas antes de
  qualquer publicação; disponibilizar código e agregados, não cópias de
  documentos ou dados pessoais desnecessários.
