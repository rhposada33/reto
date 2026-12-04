# Empório AI Agent

Protótipo de atendimento em português para a Empório da Música, loja fictícia de instrumentos
musicais em Campo Grande, MS. O agente consulta catálogo, estoque, promoções, pedidos autorizados
e políticas, combinando regras determinísticas com Gemini, ferramentas e recuperação local.

Os CSVs e o PDF da avaliação original não foram disponibilizados. Os dados em `data/raw` e a
política são **sintéticos e reproduzíveis**. Preços, pessoas, pedidos e políticas não representam
uma empresa real. Veja o [dicionário de dados](data/README.md) e as [conversas executadas](docs/examples/conversations.md).

## Arquitetura

```mermaid
flowchart LR
    U[Cliente] --> UI[Streamlit ou CLI]
    UI --> G[LangGraph: conversa em memória]
    G <--> L[Gemini: ferramentas e resposta]
    G --> T[Ferramentas LangChain]
    T --> A[Casos de uso e regras de domínio]
    A --> P[Portas de repositório]
    P --> DB[(SQLite: catálogo e pedidos)]
    T --> R[Busca de políticas]
    R --> V[(ChromaDB: fragmentos e metadados)]
    R --> E[E5 multilíngue local]
    PDF[PDF fictício] --> I[Extração e indexação explícitas]
    I --> E
    I --> V
```

O domínio e os contratos de aplicação independem dos adapters. Consultas estruturadas fornecem
preços, estoque e pedidos. O RAG recupera trechos de políticas com seção e página; o modelo recebe
esses resultados como dados e produz a resposta. O grafo mantém o histórico em memória durante a
sessão e limita iterações de ferramentas.

## Tecnologias

| Tecnologia | Uso |
| --- | --- |
| Python 3.12, uv, Pydantic | Runtime, dependências reproduzíveis e configuração validada |
| LangGraph, LangChain, Gemini | Conversa, ferramentas e geração de linguagem |
| SQLite, SQLAlchemy | Dados operacionais e consultas com escopo de cliente |
| PyMuPDF, Sentence Transformers, ChromaDB | Extração de políticas, embeddings locais e busca vetorial |
| Streamlit | Interface de demonstração local |
| Pytest, Ruff, Mypy | Testes determinísticos e verificações estáticas |

SQLite e ChromaDB permitem executar o protótipo localmente. O modelo multilíngue
`intfloat/multilingual-e5-small` roda em CPU e mantém embeddings independentes do Gemini.
O Gemini usa a API Google e requer rede. As decisões estão em [docs/adr](docs/adr).

## Instalação a partir de um clone

Pré-requisitos: Git, internet para dependências e modelo, e uma chave da Gemini API. Instale o
[uv](https://docs.astral.sh/uv/getting-started/installation/) e execute na raiz do clone:

```shell
uv python install 3.12
uv sync --locked --group dev --extra ui --extra ai --extra persistence --extra retrieval --extra synthetic-data
```

Copie `.env.example` para `.env` e configure `GOOGLE_API_KEY` localmente. No PowerShell:

```powershell
Copy-Item .env.example .env
```

No Linux ou macOS use `cp .env.example .env`. O modelo padrão é `gemini-3.5-flash-lite`,
configurável em `LLM_MODEL`. A disponibilidade e a cota gratuita dependem da conta Google.
Nunca publique a chave. O arquivo `.env` é ignorado pelo Git.

### Preparar dados e índice

Os dados sintéticos já estão versionados. Valide-os e crie a base e o índice locais:

```shell
uv run --no-sync python -m scripts.validate_synthetic_data
uv run --no-sync python -m scripts.ingest_data
uv run --no-sync python -m scripts.download_embedding_model
uv run --no-sync python -m scripts.index_policies
```

O download obtém o modelo E5 na revisão configurada. O índice fica em `data/processed/chroma`
e o SQLite em `data/processed/emporio.db`, ambos fora do Git. O indexador reutiliza um índice
compatível; acrescente `--rebuild` para substituí-lo. A ingestão também recusa substituir uma
base existente sem `--rebuild`.

Para reproduzir os arquivos sintéticos em outro diretório, sem alterar os versionados:

```shell
uv run --no-sync python -m scripts.generate_synthetic_data --seed 42 --reference-date 2026-12-01 --output-dir data/generated-preview
uv run --no-sync python -m scripts.validate_synthetic_data --input-dir data/generated-preview
```

O gerador aceita `--overwrite` para substituir explicitamente arquivos gerados. O PDF preserva
texto selecionável e proveniência por seção e página. O indexador usa prefixos E5 `passage:` e
`query:`, vetores normalizados e distância cosseno. Valores menores indicam maior proximidade,
não uma probabilidade de resposta correta.

## Executar

Interface Streamlit local:

```shell
uv run --no-sync streamlit run src/emporio/adapters/inbound/streamlit_app.py --server.address 127.0.0.1
```

Na barra lateral, escolha visitante anônimo ou uma identidade **fictícia**. Essas opções são
apenas demonstração, não autenticação. Trocar de identidade ou iniciar nova conversa limpa o
histórico da sessão. A interface fixa a data sintética em 01/12/2026:

| Identidade fictícia | Pedido de exemplo |
| --- | --- |
| `CUS-0001` | `ORD-0001` — pagamento pendente |
| `CUS-0002` | `ORD-0002` — enviado |
| `CUS-0003` | `ORD-0003` — entregue |

O chat de terminal é anônimo. `--demo-date` usa a data sintética e `--show-tools` mostra as
ferramentas chamadas:

```shell
uv run --no-sync python -m scripts.chat --demo-date --show-tools
```

Digite `sair` para encerrar. Para inspecionar candidatos de políticas diretamente:

```shell
uv run --no-sync python -m scripts.search_policies "Qual é o horário de funcionamento da loja?" --top-k 3
```

## Testes e qualidade

Após instalar os extras acima:

```shell
uv lock --check
uv run --no-sync pytest -q
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync mypy src scripts
git diff --check
```

Os testes padrão não chamam Gemini nem baixam modelos. O teste local de embeddings reais é
opt-in e requer o modelo em cache:

```shell
uv run --no-sync pytest -o addopts='' -m real_embedding tests/integration/test_real_e5_embeddings.py
```

## Decisões e limitações

- A seleção de identidade na interface simula um contexto confiável; autenticação real e
  autorização de usuários são necessárias antes de qualquer uso real.
- Preços usam centavos inteiros; filtros do catálogo usam preço base. Promoções são avaliadas na
  data local e descontos usam `ROUND_HALF_UP`. Pedidos conservam preços históricos.
- A avaliação de devolução é preliminar, requer análise humana e segue uma política fictícia cuja
  premissa de sete dias precisa de revisão jurídica.
- O RAG retorna candidatos sem limiar de relevância validado. Perguntas fora de escopo podem
  recuperar trechos, e o Gemini pode produzir respostas imprecisas. Não há avaliação formal de
  recuperação nem garantia completa contra instruções maliciosas em documentos.
- O histórico é apenas em memória. O rebuild do índice publica uma geração verificada, sem
  transação distribuída ou coordenação completa entre processos. Reinicie o serviço após o rebuild.
- Melhorias futuras incluem autenticação real, avaliação formal de recuperação e do agente,
  maior cobertura de segurança e operação com dados oficiais mapeados e validados.

## Desenvolvimento com assistência

Codex foi utilizado como assistente durante inspeção, implementação, documentação e testes
incrementais. As decisões foram registradas nos ADRs. Os exemplos documentados representam
execuções observadas e não constituem métricas de produção.
