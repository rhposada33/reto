"""Generate the selectable-text fictional store policy PDF."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from reportlab import rl_config
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def write_policy_pdf(output_path: Path, store: dict[str, str], reference_date: date) -> None:
    """Write a selectable-text, ten-page fictional Portuguese store policy."""
    styles = _policy_styles()
    story: list[Any] = _policy_cover(styles, store, reference_date)
    story.append(PageBreak())
    story.extend(_policy_table_of_contents(styles))
    story.append(PageBreak())

    page_sections = (
        (POLICY_SECTIONS[0], POLICY_SECTIONS[1]),
        (POLICY_SECTIONS[2], POLICY_SECTIONS[3]),
        (POLICY_SECTIONS[4], POLICY_SECTIONS[5]),
        (POLICY_SECTIONS[6],),
        (POLICY_SECTIONS[7],),
        (POLICY_SECTIONS[8],),
        (POLICY_SECTIONS[9],),
        (POLICY_SECTIONS[10],),
    )
    for page_number, sections in enumerate(page_sections, start=3):
        for number, title, paragraphs in sections:
            story.append(Paragraph(f'<a name="sec{number}"/>{number}. {title}', styles["section"]))
            for text in paragraphs:
                rendered_text = text.format(reference_date=reference_date.isoformat())
                if rendered_text.startswith("- "):
                    story.append(Paragraph(f"&#8226; {rendered_text[2:]}", styles["bullet"]))
                else:
                    story.append(Paragraph(rendered_text, styles["body"]))
                story.append(Spacer(1, 2.2 * mm))
        if page_number < 10:
            story.append(PageBreak())

    output_path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=22 * mm,
        leftMargin=22 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="Políticas fictícias — Empório da Música",
        author="Empório da Música — documento sintético de avaliação",
        subject="Políticas fictícias para avaliação técnica; não são política comercial real",
    )
    rl_config.invariant = 1
    document.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)


POLICY_SECTIONS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "01",
        "Informações da loja",
        (
            "A Empório da Música deste documento é uma loja inteiramente fictícia criada "
            "para uma avaliação técnica. Sua unidade simulada fica em Campo Grande, MS, "
            "no fuso America/Campo_Grande.",
            "Endereço fictício: Rua dos Acordes Cenográficos, 0, Centro, Campo Grande - "
            "MS, CEP 00000-000. Contato fictício: "
            "atendimento@emporiodamusica.example.com. Nenhum endereço ou contato real é "
            "representado.",
            "Esta política tem versão 1.0 e referência em {reference_date}. Os dados e "
            "exemplos associados são sintéticos. Este documento não foi revisado "
            "juridicamente nem descreve uma empresa real.",
        ),
    ),
    (
        "02",
        "Horários de atendimento",
        (
            "O horário comercial e o atendimento presencial seguem o horário local de "
            "Campo Grande (America/Campo_Grande): de segunda a sexta-feira, das 09:00 às "
            "18:00; aos sábados, das 09:00 às 13:00; aos domingos, fechado.",
            "Feriados, eventos excepcionais e indisponibilidade de atendimento podem "
            "alterar o funcionamento. Como esta loja é fictícia, não há canal real ou "
            "equipe disponível.",
        ),
    ),
    (
        "03",
        "Formas de pagamento",
        (
            "As formas simuladas de pagamento são Pix, cartão de crédito, cartão de "
            "débito e dinheiro para compras presenciais. A disponibilidade em uma compra "
            "dependeria do canal e da confirmação apresentada no pedido.",
            "Um pedido online só é considerado pago quando o sistema registrar a "
            "confirmação da transação. Um comprovante informado pelo cliente, sozinho, "
            "não autoriza afirmar que o pagamento foi aprovado.",
            "- Estados sintéticos: pendente indica que não há confirmação; pago indica "
            "confirmação registrada; falho indica que a tentativa não foi aprovada; "
            "reembolsado indica devolução registrada.",
        ),
    ),
    (
        "04",
        "Disponibilidade de produtos",
        (
            "A disponibilidade deve ser consultada no registro estruturado de estoque. "
            "Uma quantidade zero significa indisponibilidade no conjunto de dados. "
            "Estoque pode mudar e uma consulta não reserva o item.",
            "Produtos inativos não estão disponíveis para venda, mesmo que um registro "
            "sintético de estoque indique unidades. Se o produto estiver inativo, "
            "esgotado ou ausente do catálogo, o atendimento deve informar a condição "
            "consultada sem prometer reposição.",
            "Os cadastros e quantidades desta avaliação são fictícios e não refletem "
            "estoque de uma loja real.",
        ),
    ),
    (
        "05",
        "Preços e promoções",
        (
            "Todos os preços do catálogo desta avaliação são valores sintéticos em reais, "
            "armazenados nos dados como centavos inteiros. Não são cotações ou preços de "
            "mercado. O preço consultado deve ser apresentado como pertencente ao "
            "catálogo fictício e à data da consulta.",
            "Uma promoção só é válida quando está marcada como ativa e a data local de "
            "consulta está entre starts_at e ends_at, inclusive. Promoções futuras ou "
            "encerradas não devem ser anunciadas como atuais.",
            "Descontos de promoções não são aplicados retroativamente a pedidos "
            "anteriores. Os descontos de pedidos históricos são registrados por linha e "
            "não devem ser recalculados a partir da promoção vigente.",
        ),
    ),
    (
        "06",
        "Processamento de pedidos",
        (
            "O status deve vir do pedido estruturado. Pendente de pagamento aguarda "
            "confirmação; confirmado e em processamento foram pagos e ainda não foram "
            "enviados; enviado está em trânsito; entregue registra recebimento; cancelado "
            "encerrou o fluxo antes do envio neste conjunto sintético; devolvido registra "
            "uma devolução aprovada.",
            "Um pedido não deve ser descrito como confirmado ou pago antes de "
            "payment_status registrar paid. Pedidos cancelados ou devolvidos exigem que o "
            "atendimento confira também o estado do pagamento antes de explicar eventual "
            "reembolso.",
            "Solicitações de cancelamento após o envio, divergências entre status ou "
            "pedidos sem dados suficientes devem ser encaminhados ao atendimento humano, "
            "sem prometer que a alteração foi concluída.",
        ),
    ),
    (
        "07",
        "Entregas e rastreamento",
        (
            "Para pedidos online, o pedido estruturado pode exibir uma estimativa de "
            "entrega. A estimativa é informativa, não uma garantia. O código de "
            "rastreamento só deve ser informado quando estiver presente no pedido.",
            "Uma entrega é considerada atrasada para esta demonstração quando o pedido "
            "segue como enviado e a data estimada já passou, sem registro de entrega. O "
            "atendente deve reconhecer o atraso e encaminhar o caso para análise humana; "
            "não deve inventar uma nova data.",
            "Compras presenciais podem ser entregues no ato e, por isso, não têm envio ou "
            "rastreamento. Data estimada futura é permitida mesmo que seja posterior à "
            "data de referência dos dados.",
        ),
    ),
    (
        "08",
        "Trocas, devoluções e direito de arrependimento",
        (
            "Para compras online, este material adota provisoriamente uma janela de sete "
            "dias corridos contados do recebimento para solicitar o exercício do direito "
            "de arrependimento. É uma premissa de projeto que requer verificação jurídica "
            "antes de qualquer uso real; não é aconselhamento jurídico, não é uma "
            "descrição exaustiva da legislação e não limita outros direitos do "
            "consumidor.",
            "Para compras presenciais sem defeito, uma troca em até sete dias corridos da "
            "compra é uma política voluntária fictícia da loja, sujeita à análise do "
            "estado do produto, acessórios e comprovante. Essa regra interna não "
            "substitui direitos aplicáveis ao consumidor.",
            "A solicitação deve ser registrada e analisada por uma pessoa. Após "
            "aprovação, o reembolso é solicitado pelo meio de pagamento original; prazos "
            "de processamento podem depender da instituição de pagamento. Não se deve "
            "afirmar que o dinheiro já foi devolvido antes da confirmação.",
            "- Casos fora dessas premissas, produtos usados, divergências ou dúvidas "
            "legais devem ser escalados para atendimento humano.",
        ),
    ),
    (
        "09",
        "Garantia e produtos com defeito",
        (
            "Em caso de possível defeito, o cliente deve apresentar o pedido ou "
            "comprovante e uma descrição do problema. A equipe fictícia registraria o "
            "relato e orientaria os próximos passos conforme as informações aplicáveis ao "
            "produto.",
            "A garantia do fabricante pode variar por produto e deve ser conferida no "
            "documento correspondente. Esta política não fixa prazos legais, não decide a "
            "causa de um defeito e não substitui direitos previstos em lei.",
            "Casos de garantia, danos, reparos, mau funcionamento ou dúvida sobre "
            "cobertura devem ser avaliados por atendimento humano. Não se deve negar "
            "cobertura nem prometer conserto ou troca sem análise.",
        ),
    ),
    (
        "10",
        "Privacidade e identificação do cliente",
        (
            "Para localizar um pedido, o atendimento deve solicitar somente os dados "
            "mínimos necessários, como o identificador do pedido e uma confirmação de "
            "identidade adequada. A autorização é uma decisão do sistema e da equipe, "
            "nunca do modelo de linguagem.",
            "Não divulgue dados de outro cliente, e-mail completo, endereço ou histórico "
            "sem autorização verificada. Não solicite CPF, dados de cartão, senhas ou "
            "códigos de autenticação por chat.",
            "Os nomes, e-mails e pedidos incluídos nos arquivos da avaliação são "
            "sintéticos. Os e-mails usam o domínio reservado example.com e não "
            "identificam pessoas reais.",
        ),
    ),
    (
        "11",
        "Atendimento humano e situações excepcionais",
        (
            "Solicite avaliação humana em casos de atraso, pedido não localizado, "
            "pagamento divergente, cancelamento após envio, devolução, garantia, possível "
            "fraude, privacidade, conflito entre registros ou pergunta legal.",
            "Contato demonstrativo não real: atendimento@emporiodamusica.example.com. "
            "Horário de referência: segunda a sexta, 09:00-18:00; sábado, 09:00-13:00; "
            "domingo, fechado, sempre no horário America/Campo_Grande.",
            "O agente deve explicar quando não consegue confirmar um fato, pedir apenas a "
            "informação necessária e não simular uma ação humana, reembolso ou alteração "
            "de pedido que não tenha ocorrido.",
        ),
    ),
)


def _policy_styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "SyntheticTitle",
            parent=base["Title"],
            fontName="Helvetica-Bold",
            fontSize=25,
            leading=31,
            textColor=colors.HexColor("#1c3350"),
            alignment=TA_LEFT,
            spaceAfter=8 * mm,
        ),
        "subtitle": ParagraphStyle(
            "SyntheticSubtitle",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=13,
            leading=18,
            textColor=colors.HexColor("#46617b"),
            spaceAfter=5 * mm,
        ),
        "section": ParagraphStyle(
            "PolicySection",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=19,
            textColor=colors.HexColor("#1c3350"),
            spaceBefore=2 * mm,
            spaceAfter=5 * mm,
        ),
        "body": ParagraphStyle(
            "PolicyBody",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=10,
            leading=15,
            textColor=colors.HexColor("#263747"),
            spaceAfter=1 * mm,
        ),
        "bullet": ParagraphStyle(
            "PolicyBullet",
            parent=base["BodyText"],
            fontName="Helvetica",
            fontSize=9.7,
            leading=14,
            leftIndent=4 * mm,
            firstLineIndent=-3 * mm,
            textColor=colors.HexColor("#263747"),
        ),
        "toc": ParagraphStyle(
            "PolicyTOC",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10.5,
            leading=20,
            textColor=colors.HexColor("#263747"),
        ),
        "notice": ParagraphStyle(
            "PolicyNotice",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=16,
            textColor=colors.HexColor("#704d13"),
            backColor=colors.HexColor("#fff5d6"),
            borderColor=colors.HexColor("#e5c569"),
            borderWidth=0.7,
            borderPadding=10,
            spaceBefore=5 * mm,
            spaceAfter=7 * mm,
        ),
        "toc_title": ParagraphStyle(
            "PolicyTOCTitle",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=26,
            textColor=colors.HexColor("#1c3350"),
            spaceAfter=10 * mm,
        ),
        "eyebrow": ParagraphStyle(
            "PolicyEyebrow",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#9a6312"),
            spaceAfter=8 * mm,
        ),
        "body_notice": ParagraphStyle(
            "PolicyBodyNotice",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=10,
            leading=15,
            textColor=colors.HexColor("#263747"),
        ),
    }


def _policy_cover(
    styles: dict[str, ParagraphStyle], store: dict[str, str], reference_date: date
) -> list[Any]:
    about_text = POLICY_SECTIONS[0][2][2].format(reference_date=reference_date.isoformat())
    metadata = [
        ["Versão", "1.0"],
        ["Data de referência", reference_date.isoformat()],
        ["Unidade fictícia", f"{store['city']} - {store['state']}"],
        ["Fuso horário", store["timezone"]],
        ["Contato demonstrativo", store["email"]],
    ]
    metadata_table = Table(metadata, colWidths=[42 * mm, 105 * mm], hAlign="LEFT")
    metadata_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#263747")),
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef3f7")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5df")),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return [
        Spacer(1, 16 * mm),
        Paragraph("DOCUMENTO FICTÍCIO | AVALIAÇÃO TÉCNICA", styles["eyebrow"]),
        Paragraph("Políticas da loja", styles["title"]),
        Paragraph("Empório da Música", styles["subtitle"]),
        Spacer(1, 8 * mm),
        metadata_table,
        Spacer(1, 12 * mm),
        Paragraph(about_text, styles["notice"]),
        Paragraph(
            "Material sintético para desenvolvimento e avaliação de software. "
            "Não representa uma política comercial real nem foi revisado juridicamente.",
            styles["body_notice"],
        ),
    ]


def _policy_table_of_contents(styles: dict[str, ParagraphStyle]) -> list[Any]:
    page_for_section = {1: 3, 2: 3, 3: 4, 4: 4, 5: 5, 6: 5, 7: 6, 8: 7, 9: 8, 10: 9, 11: 10}
    content: list[Any] = [Paragraph("Sumário", styles["toc_title"])]
    for number, title, _ in POLICY_SECTIONS:
        content.append(
            Paragraph(
                f'<link href="#sec{number}">{number}. {title}</link>'
                f'<font color="#75869a">{"." * 12} {page_for_section[int(number)]}</font>',
                styles["toc"],
            )
        )
    content.extend(
        [
            Spacer(1, 10 * mm),
            Paragraph(
                "As regras abaixo são premissas fictícias de avaliação. Em situações legais, "
                "de garantia ou excepcionais, o atendimento humano deve avaliar o caso.",
                styles["body_notice"],
            ),
        ]
    )
    return content


def _draw_page_chrome(page_canvas: canvas.Canvas, document: SimpleDocTemplate) -> None:
    page_canvas.saveState()
    width, height = A4
    page_canvas.setStrokeColor(colors.HexColor("#d8e0e8"))
    page_canvas.setLineWidth(0.5)
    page_canvas.line(22 * mm, height - 13 * mm, width - 22 * mm, height - 13 * mm)
    page_canvas.setFont("Helvetica", 8)
    page_canvas.setFillColor(colors.HexColor("#64778a"))
    page_canvas.drawString(22 * mm, height - 10 * mm, "Empório da Música | Política fictícia")
    page_canvas.drawRightString(width - 22 * mm, 10 * mm, f"Página {document.page}")
    page_canvas.restoreState()
