# Empório AI Agent

Base para um agente de atendimento ao cliente da Empório da Música, loja fictícia de instrumentos musicais em Campo Grande, Mato Grosso do Sul.

## Estado do projeto

O projeto contém apenas a fundação: estrutura modular, configuração, composição mínima e testes determinísticos. Ainda não há atendimento, conexões com provedores, modelos de dados, ingestão, RAG ou interfaces.

Os CSVs e o PDF de políticas citados na avaliação original não foram recebidos. ADRs registram a estratégia de dados sintéticos e políticas fictícias para fases futuras; nenhum dataset foi criado.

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

## Assistência de desenvolvimento

Codex foi usado como assistente de desenvolvimento. Resultados de execução devem ser reportados apenas após os comandos correspondentes serem executados.
