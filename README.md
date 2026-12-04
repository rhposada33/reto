# Empório AI Agent

Base para um agente de atendimento ao cliente da Empório da Música, loja fictícia de instrumentos musicais em Campo Grande, Mato Grosso do Sul.

## Estado do projeto

O projeto contém a fundação, geração de dados sintéticos e persistência operacional em SQLite. Ainda não há atendimento, conexões com provedores, RAG ou interfaces.

Os CSVs e o PDF de políticas citados na avaliação original não foram recebidos. Os arquivos em data/raw são substitutos sintéticos reproduzíveis.

## Consultas de atendimento

### Embeddings locais

O adaptador usa `intfloat/multilingual-e5-small` na CPU. O download é explícito e fixa a
revisão `614241f622f53c4eeff9890bdc4f31cfecc418b3` verificada no repositório do modelo:

    uv run --group dev --extra retrieval python -m scripts.download_embedding_model

Depois, a inferência usa somente a cópia local, compartilhando a mesma revisão do
tokenizador e dos pesos. Configure `EMBEDDING_MODEL_REVISION`, `EMBEDDING_DEVICE` e
`EMBEDDING_BATCH_SIZE` se necessário. As entradas recebem `passage:` ou `query:` uma
única vez. O adaptador verifica 384 dimensões, valores finitos e norma L2 com tolerância
de 0,0001, e rejeita entradas acima do limite do tokenizador.

Para inspecionar os 11 fragmentos e executar consultas de exemplo em memória:

    uv run --group dev --extra retrieval python -m scripts.inspect_embeddings

O teste real é opcional, requer os pesos já disponíveis e não acessa a rede:

    uv run --group dev --extra retrieval pytest -o addopts='' -m real_embedding tests/integration/test_real_e5_embeddings.py

Os resultados de similaridade são apenas um teste preliminar. Ainda não há avaliação
formal de recuperação. A revisão resolvida é informada
quando o caminho do snapshot local contém o hash solicitado.

### Busca semântica de políticas

Após baixar o modelo e criar o índice, use o serviço construído explicitamente por
`build_policy_search()` ou a CLI:

    uv run --group dev --extra retrieval python -m scripts.search_policies "Qual é o horário de funcionamento da loja?"
    uv run --group dev --extra retrieval python -m scripts.search_policies "Como funciona a garantia?" --top-k 3

O serviço valida o manifesto e os registros ao iniciar, carrega o modelo uma vez e
vincula-se à geração ativa. Recrie o serviço depois de publicar um rebuild para usar a
nova geração. `RAG_TOP_K` define o limite padrão e `RAG_MAX_TOP_K` o máximo permitido.
Os resultados são trechos candidatos com fonte, seção, páginas e distância cosseno
ordenada; valores menores indicam maior proximidade e não são probabilidades.

Perguntas fora do escopo também podem retornar candidatos. A busca não classifica
pertinência, e a validação de contexto, defesas contra instruções nos documentos e
geração de respostas serão tratadas em fases futuras. Consultas não são armazenadas no
índice nem registradas pelo serviço. Erros de entrada, índice, embeddings e armazenamento
são distintos; o serviço não reconstrói o índice ou baixa modelos automaticamente.

### Índice local de políticas

O ChromaDB persiste os fragmentos e vetores de políticas em `data/processed/chroma`,
ignorado pelo Git. Execute `uv run --group dev --extra retrieval python -m scripts.index_policies`
para criar o índice ou validar e reutilizar uma geração compatível. O comando `uv run
--group dev --extra retrieval python -m scripts.index_policies --rebuild` cria uma nova
geração. A primeira execução requer o modelo já baixado conforme as instruções acima.

O manifesto `store_policies.manifest.json` registra o hash do PDF, revisão do modelo,
dimensão, normalização, estratégia de fragmentação, parâmetros e hash dos registros.
Antes do uso, a verificação confere a compatibilidade e todos os textos, metadados,
identificadores e vetores. Uma geração incompatível exige rebuild explícito. A ausência
de versão documental é representada por uma string vazia nos metadados do ChromaDB e
por `null` no manifesto.

Cada rebuild cria uma coleção isolada. O manifesto ativo só é substituído depois da
verificação, por renomeação atômica no mesmo diretório. Falhas antes da publicação
preservam a geração anterior. Não existe transação distribuída entre o ChromaDB e o
manifesto. Uma trava por arquivo impede escritores simultâneos desta ferramenta; se o
processo for encerrado abruptamente, a trava pode precisar de remoção manual após
confirmar que não há indexação em andamento. Gerações antigas e órfãs podem ocupar
espaço e não são removidas automaticamente. No Windows, arquivos abertos por outros
processos podem impedir operações. Distância cosseno menor indica maior similaridade;
não é probabilidade ou confiança. A busca vetorial de baixo nível não gera respostas.

Após a ingestão, use `build_application()` e feche os recursos com `app.close()`. O catálogo oferece busca, detalhes por ID, SKU ou nome, disponibilidade por quantidade, preço e promoções vigentes. A busca filtra pelo preço base antes do limite. A cotação usa centavos de BRL, arredonda o desconto com ROUND_HALF_UP e encaminha promoções simultâneas para revisão.

Os casos de pedido consultam situação, histórico, entrega e devolução preliminar. O contexto de cliente deve vir de uma fronteira confiável. Um identificador digitado em conversa não comprova identidade. A consulta da loja usa os dados cadastrais estruturados. Autenticação real, RAG e orquestração por LLM estão planejados para fases futuras.

As datas seguem America/Campo_Grande. Para reproduzir a demonstração, injete `build_application(today=lambda: date(2026, 12, 1))` com `date` de `datetime`. Um envio sem entrega está atrasado no dia seguinte à estimativa. Para arrependimento online, o recebimento é o dia zero e o dia sete está incluído. A decisão é preliminar e exige análise humana, inclusive para compras presenciais, defeitos e exceções. O fim da janela fictícia não extingue outros direitos.

## Ambiente local

### Inspeção das políticas

O processamento do PDF extrai blocos de texto e seções numeradas, exclui o sumário e
preserva as páginas de origem. O fragmentador mantém parágrafos e títulos de seção,
divide parágrafos extensos e aplica sobreposição quando há espaço. O identificador
SHA-256 de cada fragmento inclui hash do documento, seção, posição, versão da estratégia,
configuração e conteúdo, sem depender do caminho nem do relógio.

O tokenizador de `intfloat/multilingual-e5-small` conta o prefixo `passage:`, título,
conteúdo e tokens especiais. Instale o extra `retrieval` e baixe previamente apenas os
arquivos do tokenizador com `huggingface_hub.snapshot_download`, usando o modelo acima e
`allow_patterns=['tokenizer.json','tokenizer_config.json','special_tokens_map.json',
'sentencepiece.bpe.model','config.json']`. A inspeção usa apenas os arquivos em cache:

    uv run --group dev --extra persistence --extra synthetic-data --extra retrieval python -m scripts.inspect_policy_document --show-text

Os limites iniciais são 300 tokens e sobreposição de até 50 tokens, configuráveis via
`RAG_CHUNK_SIZE_TOKENS` e `RAG_CHUNK_OVERLAP_TOKENS`. O tamanho é verificado contra o
limite real do tokenizador. A extração depende de texto selecionável e cabeçalhos de
seção numerados, e deve ser avaliada para documentos de estrutura diferente. A inspeção
não cria embeddings ou índice de busca. A recuperação semântica permanece pendente.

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

## Gemini e ferramentas

### Interface Streamlit

Instale os extras com:

    uv sync --group dev --extra ui --extra ai --extra persistence --extra retrieval --extra synthetic-data

Depois de configurar a chave Gemini, carregar os CSVs e criar o índice de políticas,
inicie a interface local:

    uv run --group dev --extra ui --extra ai --extra persistence --extra retrieval --extra synthetic-data streamlit run src/emporio/adapters/inbound/streamlit_app.py --server.address 127.0.0.1

A barra lateral oferece uma sessão anônima e clientes sintéticos selecionados. Essas
identidades são apenas para demonstração e não constituem autenticação. Alterar a
identidade ou selecionar **Nova conversa** limpa o histórico da sessão. A interface usa
a data sintética de 01/12/2026; nomes de ferramentas e fontes recuperadas aparecem nos
painéis expansíveis das respostas. O histórico fica na memória da sessão do navegador.

O agente conversacional usa LangGraph, ferramentas existentes e histórico em memória.
Após configurar Gemini, banco e índice, inicie o chat anônimo com:

    uv run --group dev --extra ai --extra persistence --extra retrieval --extra synthetic-data python -m scripts.chat --demo-date --show-tools

Use `sair` para encerrar. `--demo-date` fixa a data sintética para demonstração e
`--show-tools` exibe os nomes das ferramentas chamadas. Sem a opção de data, usa-se o
relógio real. A sessão interativa não autentica clientes. O roteiro de validação
`python -m scripts.validate_conversation` usa um identificador fictício injetado como
contexto confiável para exercitar pedidos, sem implementar autenticação.

Instale os extras necessários com `uv sync --group dev --extra ai --extra persistence
--extra retrieval --extra synthetic-data`. Configure `GOOGLE_API_KEY` no arquivo local
`.env` e mantenha a chave fora do Git. O modelo configurável padrão é
`gemini-3.5-flash-lite`: a API informou que `gemini-2.5-flash` não está disponível para
novos usuários. Timeout, tentativas e limite de iterações usam as configurações existentes.

Após criar o banco e o índice de políticas e baixar o modelo de embeddings, execute
`uv run --group dev --extra ai --extra persistence --extra retrieval --extra synthetic-data
python -m scripts.validate_gemini`. A validação usa os dados fictícios e fixa a data em
2026-12-01 para reproduzir as promoções da demonstração. A composição normal usa o relógio
real. O serviço expõe busca de produtos, detalhes, pedido autorizado, promoções, políticas,
avaliação preliminar de devolução e dados da loja. A identidade é fornecida pelo contexto
confiável da aplicação. A fase atual ainda não implementa autenticação real.

O Gemini seleciona ferramentas e gera a resposta a partir dos resultados. O provedor pode
retornar texto impreciso: valide as respostas antes de uso real. Trechos recuperados são
dados não confiáveis. O limite gratuito e as cotas dependem da conta Google configurada.

Codex foi usado como assistente de desenvolvimento. Resultados de execução devem ser reportados apenas após os comandos correspondentes serem executados.
