# Dados sintéticos

## Motivo e escopo

Os arquivos CSV e o PDF de políticas citados na avaliação original não foram recebidos. Estes arquivos são substitutos inteiramente fictícios, criados para testar consultas estruturadas, validação, recuperação futura e cenários de atendimento. Não são dados oficiais da Empório da Música nem preços de mercado.

Os dados são gerados localmente com Faker pt_BR e a biblioteca padrão do Python. A CLI está em scripts/generate_synthetic_data.py; construção de registros, documento de política, esquemas e validador ficam em módulos separados sob scripts/. Não há coleta, raspagem, acesso à rede, chamada a LLM ou inicialização de banco de dados. Nomes são sintéticos; e-mails usam o domínio reservado example.com; não há CPF, telefone ou endereço residencial de cliente.

## Geração e validação

Instale o runtime e o grupo necessário:

    uv python install 3.12
    uv sync --group dev --extra synthetic-data

Na raiz do repositório:

    uv run --group dev --extra synthetic-data python -m scripts.generate_synthetic_data
    uv run --group dev --extra synthetic-data python -m scripts.validate_synthetic_data

Por padrão, a configuração fornece seed 42, data de referência 2026-12-01 e data/raw como diretório de saída. Esses valores podem ser definidos em .env pelas opções SYNTHETIC_DATA_SEED, SYNTHETIC_REFERENCE_DATE e RAW_DATA_PATH, ou substituídos na CLI:

    uv run --group dev --extra synthetic-data python -m scripts.generate_synthetic_data --seed 42 --reference-date 2026-12-01 --output-dir data/raw

O gerador valida uma área temporária antes de publicar qualquer artefato. Se qualquer nome de saída já existir, a geração para sem alterar os arquivos. Para substituir explicitamente os arquivos gerados, use --overwrite. Arquivos sem nomes gerados, como .gitkeep, são preservados.

O mesmo seed, a mesma data de referência e as mesmas versões travadas produzem os mesmos CSVs e manifesto. O PDF usa metadados invariantes do ReportLab e seu texto extraído e paginação são testados. O contrato é de conteúdo PDF equivalente, não de identidade binária entre versões de ReportLab ou plataformas.

## Arquivos e quantidades

| Arquivo | Linhas de dados | Conteúdo |
| --- | ---: | --- |
| raw/categories.csv | 12 | Categorias do catálogo |
| raw/products.csv | 150 | Identidade, descrição, preço sintético e estado do produto |
| raw/inventory.csv | 150 | Uma quantidade por produto |
| raw/customers.csv | 100 | Clientes fictícios sem dados de contato reais |
| raw/orders.csv | 300 | Pedidos, pagamentos, datas e valores agregados |
| raw/order_items.csv | 750 | Itens e valores históricos por linha |
| raw/promotions.csv | 20 | Promoções ativas, encerradas, futuras e desabilitadas |
| raw/store.csv | 1 | Identidade da loja fictícia |
| raw/evaluation_fixtures.json | 21 cenários | Metadados factuais para avaliação futura; não é fonte operacional |
| raw/politicas_da_loja.pdf | 10 páginas | Política fictícia em português, com texto selecionável |

## Dicionário e relacionamentos

- categories.csv: category_id identifica; name e description descrevem.
- products.csv: product_id identifica e sku é único; category_id referencia categorias. price_cents é preço sintético atual; active indica se o produto pode ser vendido; created_at é a data local de cadastro.
- inventory.csv: product_id é a chave e também referencia um produto; quantity_available pode ser zero. Produto inativo não é vendável, mesmo se houver quantidade.
- customers.csv: customer_id identifica; name, email, city, state e created_at são sintéticos. E-mails são exclusivos e terminam em @example.com.
- orders.csv: order_id identifica; customer_id referencia cliente. Campos de status, canal e pagamento descrevem o estado simulado. Datas sem evento aplicável ficam vazias.
- order_items.csv: order_item_id identifica; order_id e product_id referenciam pedido e produto. unit_price_cents é o preço histórico da compra e não é recalculado pelo preço atual.
- promotions.csv: promotion_id identifica; product_id referencia produto. A promoção é válida quando active=true e a data de referência está entre starts_at e ends_at, inclusive.
- store.csv: registro único com identidade fictícia, localização cênica, contato reservado e fuso.

Relações: categoria 1:N produtos; produto 1:1 inventário; cliente 1:N pedidos; pedido 1:N itens; produto 1:N itens históricos e promoções.

## Valores, datas e regras

Todos os valores monetários são inteiros em centavos de BRL; não se usa ponto flutuante. Em order_items.csv, discount_cents é desconto da linha inteira: total_cents = quantity × unit_price_cents − discount_cents. No pedido, subtotal_cents soma valores brutos das linhas, discount_cents soma os descontos de linha, shipping_cents registra frete e total_cents = subtotal − descontos + frete.

Datas CSV usam ISO 8601 YYYY-MM-DD como dia de calendário local da loja em America/Campo_Grande. A data de referência padrão é 2026-12-01; o gerador nunca consulta a data atual do sistema. Datas estimadas de entrega podem ser futuras; os demais eventos não ultrapassam a referência.

Status de pedido: pending_payment aguarda confirmação; confirmed e processing estão pagos e ainda sem envio; shipped está em trânsito; delivered foi recebido; cancelled encerrou antes de envio neste conjunto; returned foi devolvido após entrega. Compatibilidade com pagamento é validada: pendente, pago, falho e reembolsado conforme o status.

Limites de validade das promoções são inclusivos. Promoções são associadas a produtos distintos e nenhuma promoção efetiva é associada aos oito produtos de referência. Descontos históricos são por linha e não derivam retroativamente das promoções.

## Fixtures de avaliação

O manifesto registra IDs de produto, pedido e promoção com resultados factuais esperados para: violões disponíveis até R$ 1.000, preço exato, esgotado, inativo, produto desconhecido, nome ambíguo, modelos parecidos, promoção vigente/encerrada/futura/desabilitada, pedido desconhecido, pedidos de clientes diferentes, pagamento pendente, envio atrasado com rastreamento, entrega recente, entrega online há mais de sete dias, compra presencial, cancelamento e devolução.

Esses metadados servem somente para avaliações futuras. Código de atendimento não deve carregá-los como fonte de fatos operacionais.

Produtos de referência com IDs estáveis: PRD-0001 Yamaha C40; PRD-0002 Giannini N-14; PRD-0003 Tagima Memphis AC39; PRD-0004 Takamine GD20; PRD-0005 Fender Player Stratocaster; PRD-0006 Yamaha PSR-E373; PRD-0007 Roland TD-07KV; PRD-0008 Shure SM58. SKUs estão no manifesto e no catálogo.

## Política fictícia e limitações

A política descreve horários, pagamentos, estoque, promoções, pedidos, entregas, trocas, devoluções, garantias, privacidade e escalonamento humano. Ela é ficcional e não foi revisada juridicamente. A regra provisória de sete dias corridos para arrependimento em compras online é uma premissa que precisa de revisão jurídica antes de qualquer uso real; não é aconselhamento exaustivo nem limita outros direitos. Casos legais, de garantia ou excepcionais devem ser encaminhados a uma pessoa.

Os arquivos originais continuam ausentes. Quando forem fornecidos, substitua os dados sintéticos após mapear e validar os esquemas; não misture registros fictícios com dados oficiais sem provenance explícita.
