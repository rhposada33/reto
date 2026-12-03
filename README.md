# Empório AI Agent

Base para um agente de atendimento ao cliente da Empório da Música, loja fictícia de instrumentos musicais em Campo Grande, Mato Grosso do Sul.

## Estado do projeto

Este repositório está na fase inicial de fundação. Ainda não há funcionalidades de atendimento, integração com provedores ou dados de demonstração.

Os arquivos CSV e o PDF de políticas mencionados na avaliação original não foram recebidos. As próximas etapas poderão usar dados sintéticos reproduzíveis e políticas fictícias, documentados como tais, até que os materiais de origem estejam disponíveis.

## Desenvolvimento local

O projeto tem como alvo Python 3.12 e usa `uv` para gerenciar dependências e ambientes. Instale o `uv` seguindo a [documentação oficial](https://docs.astral.sh/uv/getting-started/installation/) e, na raiz do projeto, execute:

```powershell
uv sync --extra dev
```

Copie `.env.example` para `.env` para ajustar a configuração local. A chave Gemini é opcional para carregar a configuração e executar testes determinísticos; integrações futuras deverão validá-la ao serem inicializadas.

## Assistência de desenvolvimento

Codex foi usado como assistente de desenvolvimento na criação desta fundação. Alterações e resultados de execução devem ser revisados e reportados sem inventar métricas ou resultados.
