"""Generates the seller brochure for the calculation without a rate (down payment, then the
remainder split evenly over the term).

The design is a two page PDF whose second page is mostly empty. The app shares a single image,
so both pages are drawn here one under the other on one tall page. Positions, sizes and colors
were measured from the design PDF; its text widths match PyMuPDF's built-in Helvetica.

How the figures relate to the app's calculator:
  Liste fiyatı  = the app's "Gayrimenkul Fiyatı"
  Aylık taksit  = (liste fiyatı - down payment) / term
  Tapu harcı    = 2% of the list price, deducted from the down payment

seller_generator.py still draws the earlier brochure, for requests that carry a monthly rate.
"""

import fitz

from .generator import BrochureCalculationError
from .seller_generator import BOLD, REGULAR, _Canvas, _fmt, _percent_object, _rgb, _tl

TITLE_DEED_FEE_RATE = 0.02  # of the list price, deducted from the down payment
MORTGAGE_FEE_RATE = 0.02  # of the list price, only if the seller asks for a mortgage

NAVY = _rgb("0f294a")
ORANGE = _rgb("d97706")
DARK_ORANGE = _rgb("b45309")
TEXT = _rgb("1e293b")
CONTACT = _rgb("334155")
CAPTION = _rgb("64748b")
WHITE = _rgb("ffffff")
STRIPE = _rgb("f8fafc")
HIGHLIGHT = _rgb("fef3c7")
BORDER = _rgb("cbd5e1")
RULE = _rgb("e2e8f0")

# The app's preview uses the same proportions (BrochurePreviewScreen.tsx).
PAGE_WIDTH, PAGE_HEIGHT = 595, 1035
LEFT, RIGHT = 51.0, 544.5
BODY_SIZE, SMALL_SIZE = 10.5, 9.5
BULLET_TEXT_LEFT = 64.5
COLUMNS = (51.0, 278.2, 396.8, 544.5)  # table column edges
COLUMN_TEXT = (59.3, 285.8, 404.0)


def compute(price: float, down_payment: float, term_months: int) -> dict:
    if price <= 0 or term_months <= 0 or down_payment < 0 or down_payment >= price:
        raise BrochureCalculationError("Geçersiz hesaplama girdileri.")

    remaining = price - down_payment
    fee = price * TITLE_DEED_FEE_RATE
    down_pct = round(down_payment / price * 100)
    rest_pct = 100 - down_pct

    return {
        "term": term_months,
        "price": price,
        "down_payment": down_payment,
        "title_deed_fee": fee,
        "net_down_payment": down_payment - fee,
        "remaining": remaining,
        "installment": remaining / term_months,
        "net_total": price - fee,
        "mortgage_fee": price * MORTGAGE_FEE_RATE,
        "down_share": f"%{down_pct}",
        "rest_share": f"%{rest_pct}",
        # "%30’unu" and "%70’i": the possessive is the accusative form minus its last two letters.
        "down_share_object": _percent_object(down_pct),
        "rest_share_object": _percent_object(rest_pct),
        "rest_share_possessive": _percent_object(rest_pct)[:-2],
    }


def _runs(*parts):
    """('plain', '*bold*') strings to the (text, font) runs that paragraph() takes."""
    return [(p[1:-1], BOLD) if p.startswith("*") else (p, REGULAR) for p in parts]


def _heading(c: _Canvas, y: float, text: str):
    size = 12.5
    while BOLD.text_length(text, size) > RIGHT - 60.8:
        size -= 0.25
    c.rect(LEFT, y - 12.4, LEFT + 3, y + 3.6, ORANGE)
    c.text(60.8, y, text, BOLD, size, NAVY)


def _bullets(c: _Canvas, y: float, items, line_step: float) -> float:
    last = y
    for i, runs in enumerate(items):
        if i:
            y = last + line_step + 3.75
        c.page.draw_circle((54.75, y - 3), 1.5, color=None, fill=TEXT)
        last = c.paragraph(BULLET_TEXT_LEFT, y, runs, TEXT, line_step, BODY_SIZE, RIGHT)
    return last


def _background(page, rect, fill):
    # overlay=False puts the fill behind the text that is already on the page.
    page.draw_rect(fitz.Rect(*rect), color=None, fill=fill, overlay=False)


def _table(c: _Canvas, top: float, data: dict) -> float:
    """Draws the payment plan table and returns its bottom edge."""
    page, term = c.page, data["term"]

    header = ("Ödeme Kalemi", "Oran / Vade", f"Tutar ({_tl(data['price'])} Bazlı)")
    for x, text in zip(COLUMN_TEXT, header):
        c.text(x, top + 15.7, text, BOLD, SMALL_SIZE, WHITE)
    _background(page, (COLUMNS[0], top, COLUMNS[-1], top + 26.2), NAVY)

    # (cells, bold flag per cell, background)
    plain, strong = (False, False, False), (True, True, True)
    rows = [
        (("Satıcı Liste Fiyatı", "%100", _tl(data["price"])), (True, False, True), None),
        (("Satıcı Peşinat Tutarı (Brüt)", f"{data['down_share']} (Tapu Devrinde)",
          _tl(data["down_payment"])), plain, STRIPE),
        (("Satıcı Tapu Harcı Kesintisi", "%2 (Liste Fiyatı Üzerinden)",
          f"- {_tl(data['title_deed_fee'])}"), plain, None),
        (("Tapu Devrinde Satıcıya Ödenen Net Peşinat", "Peşin Nakit",
          _tl(data["net_down_payment"])), strong, HIGHLIGHT),
        ((f"Vadeli Kalan Tutar ({term} Ay Taksitlendirilen)",
          f"{data['rest_share']} ({term} Eşit Taksit)", _tl(data["remaining"])), plain, None),
        (("Satıcı Aylık Taksit Tahsilatı", f"{term} Ay × Sabit Taksit",
          f"{_tl(data['installment'])} / Ay"), plain, STRIPE),
        (("Satıcı Toplam Tahsilatı (Tapu Harcı Sonrası Net)", f"Peşinat + {term} Ay Taksit",
          _tl(data["net_total"])), strong, HIGHLIGHT),
    ]

    y = top + 26.2
    edges = [y]
    for cells, bold, fill in rows:
        last = y + 14.2
        for i, (text, is_bold) in enumerate(zip(cells, bold)):
            color = NAVY if fill == HIGHLIGHT else TEXT
            font = BOLD if is_bold else REGULAR
            last = max(last, c.paragraph(
                COLUMN_TEXT[i], y + 14.2, [(text, font)], color, 14.2, SMALL_SIZE, COLUMNS[i + 1] - 7.5
            ))
        bottom = last + 10.3
        if fill:
            _background(page, (COLUMNS[0], y, COLUMNS[-1], bottom), fill)
        y = bottom
        edges.append(y)

    for edge in edges[1:]:
        c.rect(COLUMNS[0], edge - 0.4, COLUMNS[-1], edge + 0.35, BORDER)
    for x in COLUMNS:
        c.rect(x - 0.4, edges[0], x + 0.35, edges[-1], BORDER)
    return y


def _draw(page, data: dict, line_step: float) -> float:
    """Draws the whole brochure and returns the bottom edge of what it drew."""
    c = _Canvas(page)
    term = data["term"]

    # Header
    c.text(LEFT, 62.2, "ARI LEASING", BOLD, 20, NAVY, letter_spacing=0.4)
    c.text(LEFT, 78.8, "Sinpaş Grubu İştirakidir | BDDK Lisanslı Finansal Kiralama Kuruluşu",
           BOLD, SMALL_SIZE, DARK_ORANGE)
    c.right(544.0, 64.5, "GAYRİMENKUL SATICILARI", BOLD, SMALL_SIZE, NAVY)
    c.right(544.0, 78.8, "BİLGİLENDİRME BROŞÜRÜ", BOLD, SMALL_SIZE, NAVY)
    c.rect(LEFT, 90.8, RIGHT, 92.2, NAVY)

    c.text(LEFT, 119.2, "Liste Fiyatınızı Kırmadan Değerinde Satın", BOLD, 16.5, NAVY)
    c.text(LEFT, 138, f"{data['down_share']} Peşin + {data['rest_share']} Vadeli ({term} Ay Eşit Taksit) "
           "Kurumsal Ödeme Güvencesi", BOLD, BODY_SIZE, DARK_ORANGE)

    y = c.paragraph(
        LEFT,
        165,
        _runs(
            "Piyasa durgunluğunda gayrimenkulünüzün fiyatını düşürmek veya değerinin çok altında peşin "
            "tekliflere razı olmak zorunda kalmayın. Sinpaş Grubu iştiraki ve BDDK lisanslı Arı Leasing "
            "güvencesiyle liste fiyatınızı koruyarak satış bedelinin ",
            f"*{data['down_share_object']} tapu devrinde peşin*",
            " alın, kalan ",
            f"*{data['rest_share_object']} {term} ay boyunca eşit taksitlerle*",
            " kurumsal ödeme taahhüdü altında tahsil edin.",
        ),
        TEXT,
        line_step,
        BODY_SIZE,
        RIGHT,
    )

    # Why Arı Leasing
    y += 27.7
    _heading(c, y, "Neden Arı Leasing ile Satmalısınız?")
    y = _bullets(
        c,
        y + 20.3,
        [
            _runs("*Liste Fiyatınızı Korursunuz:*",
                  " Hızlı satış için iskonto yapmanıza gerek kalmaz; gayrimenkulünüzün liste fiyatı "
                  f"üzerinden {data['down_share']} peşin ve kalan {data['rest_share_possessive']} {term} "
                  "eşit taksit şeklinde ödeme planı oluşturulur."),
            _runs(f"*{data['down_share']} Peşin Nakit Gücü:*",
                  " Tapu devri gerçekleştiği anda peşinat tutarını (satıcıya ait %2 tapu harcı mahsup "
                  "edilerek) peşin olarak hesabınızda görürsünüz."),
            _runs("*BDDK Lisanslı Kurumsal Muhatap:*",
                  " Son alıcının taksitlerini takip etmekle uğraşmazsınız; sözleşme ve ödeme "
                  "muhatabınız doğrudan Arı Leasing’dir."),
            _runs("*Nakit Akışı Örtüştürme ve Yeni Yatırım İmkânı:*",
                  f" Satıştan elde edeceğiniz peşinat ve {term} aylık düzenli taksit gelirlerini, yine "
                  "Arı Leasing aracılığıyla finanse edebileceğiniz yeni bir konut, ticari gayrimenkul, "
                  "taşıt veya makine-ekipman alımlarının taksitleriyle örtüştürebilirsiniz. Arı Leasing "
                  "çekini harcamalarınızda kullanabilirsiniz."),
        ],
        line_step,
    )

    # Payment plan table
    y += 27.8
    _heading(c, y, f"Satıcı Ödeme Planı Örneği ({_tl(data['price'])} Liste Fiyatı Bazlı)")
    y = _table(c, y + 9, data)

    # Tax and invoicing box
    top = y + 11.3
    last = c.paragraph(
        63.0,
        top + 17.3,
        _runs(
            "*Vergilendirme ve Fatura Düzeni:*",
            " Satıcının ",
            "*vergi mükellefi olması*",
            " halinde kendisine yapılacak peşinat ve taksit ödemeleri ",
            "*KDV dahil*",
            " fiyatlardır. Kesilecek faturada ödeme tutarı; ",
            "*malın fiyatı, vade farkı ve KDV*",
            " (konut için %10, ticari gayrimenkuller için %20) olarak ayrıştırılarak fatura edilir. "
            "Vergi mükellefi olmayan bireysel satıcılar ise ödemelerini gider pusulası ile KDV’siz ve "
            "stopajsız olarak alırlar.",
        ),
        TEXT,
        14.2,
        SMALL_SIZE,
        532.0,
    )
    bottom = last + 12
    _background(page, (LEFT, top, RIGHT, bottom), STRIPE)
    c.rect(LEFT, top, RIGHT, top + 0.75, BORDER)
    c.rect(LEFT, bottom - 0.75, RIGHT, bottom, BORDER)
    c.rect(RIGHT - 0.75, top, RIGHT, bottom, BORDER)
    c.rect(LEFT, top, LEFT + 3, bottom, NAVY)

    # FAQ
    y = bottom + 28.4
    _heading(c, y, "Sıkça Sorulan Sorular")
    y = _bullets(
        c,
        y + 21,
        [
            _runs("*Tapuyu devrettikten sonra kalan alacağım nasıl korunuyor?*",
                  " Tapu devri karşılığında BDDK denetimindeki Arı Leasing ile resmi tedarik sözleşmesi "
                  f"imzalanır ve {term} ay boyunca düzenli ödeme yapılır. Kalan alacak için ipotek tesisi "
                  "istenmesi halinde, satış bedelinin %2’si kadar işlem bedeli "
                  f"({_tl(data['price'])}’de {_tl(data['mortgage_fee'])}) uygulanır."),
            _runs("*Alıcı ödemelerini aksatırsa benim taksitlerim etkilenir mi?*",
                  " Hayır. Arı Leasing mülkiyeti kendi üzerine alır ve sizin ödeme planınız son alıcının "
                  "ödeme performansından bağımsız olarak eksiksiz işler."),
        ],
        line_step,
    )

    # Contact
    y += 15.7
    c.rect(LEFT, y, RIGHT, y + 0.75, NAVY)
    c.runs(LEFT, y + 16.5, [
        ("Arı Finansal Kiralama A.Ş.", BOLD, CONTACT),
        (" (Sinpaş Grubu İştirakidir) | Çağrı Merkezi: ", REGULAR, CONTACT),
        ("444 7680", BOLD, CONTACT),
        (" | E-posta:", REGULAR, CONTACT),
    ], SMALL_SIZE)
    c.text(LEFT, y + 30.7, "operasyon@arileasing.com.tr | Web: arileasing.com.tr", REGULAR, SMALL_SIZE, CONTACT)
    c.text(LEFT, y + 46.5,
           "Bu doküman bilgilendirme amaçlıdır. Kesin koşullar ve ödeme planı imzalanacak sözleşme "
           "hükümlerine tabidir.", REGULAR, 8.5, CAPTION)

    # Page footer
    rule_y = y + 68
    c.rect(LEFT, rule_y, RIGHT, rule_y + 0.75, RULE)
    c.text(LEFT, rule_y + 19.5, "Arı Leasing — Gayrimenkul Satıcıları İçin Bilgilendirme Broşürü",
           REGULAR, 8.5, CAPTION)
    return rule_y + 22


def generate_seller_plan_brochure_jpeg(
    price: float, down_payment: float, term_months: int, dpi: int = 250
) -> bytes:
    data = compute(price, down_payment, term_months)

    # Longer numbers can push a paragraph onto an extra line; tighten the line spacing until
    # everything fits on the page. 15.6pt is the design's own spacing.
    for line_step in (15.6, 15.1, 14.6, 14.1):
        doc = fitz.open()
        page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        bottom = _draw(page, data, line_step)
        if bottom <= PAGE_HEIGHT - 8 or line_step == 14.1:
            break
        doc.close()

    try:
        zoom = dpi / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        return pix.tobytes("jpeg", jpg_quality=92)
    finally:
        doc.close()
