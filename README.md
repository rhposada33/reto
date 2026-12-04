# Empório AI Agent

Base para um agente de atendimento ao cliente da Empório da Música, loja fictícia de instrumentos musicais em Campo Grande, Mato Grosso do Sul.

## Estado do projeto

O projeto contém a fundação, geração de dados sintéticos e persistência operacional em SQLite. Ainda não há atendimento, conexões com provedores, RAG ou interfaces.

Os CSVs e o PDF de políticas citados na avaliação original não foram recebidos. Os arquivos em data/raw são substitutos sintéticos reproduzíveis.

## Consultas de atendimento

Após a ingestão, use `build_application()` e feche os recursos com `app.close()`. O catálogo oferece busca, detalhes por ID, SKU ou nome, disponibilidade por quantidade, preço e promoções vigentes. A busca filtra pelo preço base antes do limite. A cotação usa centavos de BRL, arredonda o desconto com ROUND_HALF_UP e encaminha promoções simultâneas para revisão.

Os casos de pedido consultam situação, histórico, entrega e devolução preliminar. O contexto de cliente deve vir de uma fronteira confiável. Um identificador digitado em conversa não comprova identidade. A consulta da loja usa os dados cadastrais estruturados. Autenticação real, RAG e orquestração por LLM estão planejados para fases futuras.

As datas seguem America/Campo_Grande. Para reproduzir a demonstração, injete `build_application(today=lambda: date(2026, 12, 1))` com `date` de `datetime`. Um envio sem entrega está atrasado no dia seguinte à estimativa. Para arrependimento online, o recebimento é o dia zero e o dia sete está incluído. A decisão é preliminar e exige análise humana, inclusive para compras presenciais, defeitos e exceções. O fim da janela fictícia não extingue outros direitos.

## Ambiente local

Instale o `uv` seguindo a [documentação oficial](https://docs.astral.sh/uv/getting-started/installation/). Na raiz do repositório, instale o runtime alvo, fixe a versão do projeto e sincronize as dependências essenciais e de desenvolvimento:

```shell
uv python install 3.12
uv python pin 3.12
uv sync --group dev
```

O arquivo `.python-version` fixa a linha 3.12 e `uv.lock` registra a resolução. Os extras opcionais para IA, persistência, recuperação, dados sintéticos e interfaces não são instalados por esse comando; adicione-os somente quando uma fase precisar deles.

Copie `.env.example` para `.env` e ajuste as opções locais, se necessário. A chave Gemini pode permanecer vazia para configuração e testes determinísticos. Não coloque credenciais no repositório.

## Testes e qualidade

```shell
uv run --group dev pytest -v
uv run --group dev pytest --cov=emporio --cov-report=term-missing
uv run --group dev ruff check .
uv run --group dev ruff format --check .
uv run --group dev mypy src
git diff --check
```

Os testes padrão não acessam rede nem exigem credenciais. Testes que precisem de rede ou de um LLM real devem usar os marcadores `network` e `real_llm`, respectivamente.

## Dados sintéticos

A avaliação original não incluiu os CSVs nem o PDF de políticas. Para gerar os substitutos fictícios com seed e data de referência reprodutíveis:

```shell
uv sync --group dev --extra synthetic-data
uv run --group dev --extra synthetic-data python -m scripts.generate_synthetic_data
uv run --group dev --extra synthetic-data python -m scripts.validate_synthetic_data
```

O padrão é seed `42`, data `2026-12-01` e saída em `data/raw`. O gerador recusa sobrescrever arquivos existentes, a menos que seja passado `--overwrite`. Os detalhes de colunas, relacionamentos, premissas e limitações estão em [data/README.md](data/README.md). Nenhum arquivo sintético representa preço ou política oficial.

## Persistência e ingestão

Instale o extra de persistência junto com as ferramentas de desenvolvimento e os dados sintéticos:

    uv sync --group dev --extra persistence --extra synthetic-data

Valide os CSVs e importe a base operacional:

    uv run --group dev --extra persistence --extra synthetic-data python -m scripts.ingest_data

A URL padrão é sqlite:///data/processed/emporio.db; caminhos relativos são resolvidos a partir da raiz do projeto. O comando valida todos os arquivos com o validador existente, cria e testa uma base SQLite temporária e só então publica o arquivo. Uma base existente nunca é substituída sem autorização explícita:

    uv run --group dev --extra persistence --extra synthetic-data python -m scripts.ingest_data --rebuild

Também se pode indicar --input-dir e --database-url. A base é ignorada pelo Git (*.db). Os CSVs são a fonte; evaluation_fixtures.json e o PDF não são importados. Consulte data/README.md para esquema, consultas, segurança e limitações.

O bootstrap oferece build_persistence(), que constrói engine, fábrica de sessões e repositórios, mas não cria schema nem importa dados automaticamente. O chamador deve fechar o contêiner com close().

## Assistência de desenvolvimento

Codex foi usado como assistente de desenvolvimento. Resultados de execução devem ser reportados apenas após os comandos correspondentes serem executados.
