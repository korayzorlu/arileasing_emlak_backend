"""Generates the seller information brochure ("Gayrimenkul Satıcıları İçin Bilgilendirme")
for the fixed-installment calculation.

The page is drawn from scratch rather than by patching a template PDF: the amounts appear in
the middle of running sentences, so paragraphs have to re-wrap when they change. Colors,
positions and line spacing were measured from the design PDF, and its text widths match
PyMuPDF's built-in Helvetica, so no font files are needed.

How the figures relate to the app's calculator:
  Liste fiyatı  = down payment + monthly installment x term (the app's "Satış Fiyatı")
  Tapu harcı    = 2% of the app's "Gayrimenkul Fiyatı" input
"""

import fitz

from .generator import BrochureCalculationError

TITLE_DEED_FEE_RATE = 0.02  # of the property price, deducted from the down payment
MORTGAGE_FEE_RATE = 0.02  # of the list price, only if the seller asks for a mortgage
# A down payment this close to a third of the list price is described as "1/3".
THIRD_TOLERANCE = 0.025


def _rgb(hex_color: str):
    return tuple(int(hex_color[i : i + 2], 16) / 255 for i in (0, 2, 4))


NAVY = _rgb("0f2342")
GOLD = _rgb("b48a3e")
LIGHT_GOLD = _rgb("f4d078")
BURGUNDY = _rgb("7a002b")
TEXT = _rgb("1e293b")
WHITE = _rgb("ffffff")
HEADER_MUTED = _rgb("e2e8f0")
FOOTER_MUTED = _rgb("cbd5e1")
CAPTION = _rgb("64748b")
RULE = _rgb("e2e8f0")

PAGE_WIDTH, PAGE_HEIGHT = 594.96, 841.92
LEFT, RIGHT = 45.0, 549.8
TEXT_LEFT, BULLET_TEXT_LEFT = 45.4, 60.4
BODY_SIZE = 11

REGULAR = fitz.Font("helv")
BOLD = fitz.Font("hebo")
ITALIC = fitz.Font("heit")


def _pmt(rate: float, nper: int, pv: float) -> float:
    if rate == 0:
        return pv / nper
    return (rate * pv) / (1 - (1 + rate) ** (-nper))


def _fmt(value: float) -> str:
    return f"{round(value):,}".replace(",", ".")


def _tl(value: float) -> str:
    # Non-breaking space: the currency never wraps away from its amount.
    return f"{_fmt(value)} TL"


def _percent_number(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text.replace(".", ",")


def _percent_object(n: int) -> str:
    """'%52’sini' — the Turkish possessive + accusative suffix follows how the number is read."""
    ones = {1: "ini", 2: "sini", 3: "ünü", 4: "ünü", 5: "ini", 6: "sını", 7: "sini", 8: "ini", 9: "unu"}
    tens = {0: "ını", 1: "unu", 2: "sini", 3: "unu", 4: "ını", 5: "sini", 6: "ını", 7: "ini", 8: "ini", 9: "ını"}
    if n == 100:
        suffix = "ünü"
    elif n % 10:
        suffix = ones[n % 10]
    else:
        suffix = tens[n // 10]
    return f"%{n}’{suffix}"


def compute(price: float, down_payment: float, term_months: int, monthly_rate_percent: float) -> dict:
    if price <= 0 or term_months <= 0 or down_payment < 0 or down_payment >= price:
        raise BrochureCalculationError("Geçersiz hesaplama girdileri.")

    installment = _pmt(monthly_rate_percent / 100, term_months, price - down_payment)
    list_price = down_payment + installment * term_months
    net_down_payment = down_payment - price * TITLE_DEED_FEE_RATE

    ratio = down_payment / list_price
    if abs(ratio - 1 / 3) <= THIRD_TOLERANCE:
        down_share, down_share_object, rest_share_object = "1/3", "1/3’ünü", "2/3’ünü"
    else:
        pct = round(ratio * 100)
        down_share = f"%{pct}"
        down_share_object, rest_share_object = _percent_object(pct), _percent_object(100 - pct)

    return {
        "term": term_months,
        "rate": monthly_rate_percent,
        "list_price": list_price,
        "down_payment": down_payment,
        "net_down_payment": net_down_payment,
        "installment": installment,
        "net_total": net_down_payment + installment * term_months,
        "mortgage_fee": list_price * MORTGAGE_FEE_RATE,
        "down_share": down_share,
        "down_share_object": down_share_object,
        "rest_share_object": rest_share_object,
    }


class _Canvas:
    def __init__(self, page):
        self.page = page

    def rect(self, x0, y0, x1, y1, fill):
        self.page.draw_rect(fitz.Rect(x0, y0, x1, y1), color=None, fill=fill)

    def text(self, x, y, text, font, size, color, letter_spacing=0.0) -> float:
        """Draws one line starting at baseline (x, y) and returns where it ended."""
        text = text.replace(" ", " ")
        writer = fitz.TextWriter(self.page.rect, color=color)
        if letter_spacing:
            for char in text:
                writer.append((x, y), char, font=font, fontsize=size)
                x += font.text_length(char, size) + letter_spacing
        else:
            writer.append((x, y), text, font=font, fontsize=size)
            x += font.text_length(text, size)
        writer.write_text(self.page)
        return x

    def runs(self, x, y, runs, size):
        """A single line made of (text, font, color) pieces."""
        for text, font, color in runs:
            x = self.text(x, y, text, font, size, color)

    def right(self, x_right, y, text, font, size, color):
        self.text(x_right - font.text_length(text, size), y, text, font, size, color)

    def paragraph(self, x, y, runs, color, line_step, size=BODY_SIZE, right=RIGHT) -> float:
        """Word-wraps (text, font) runs from baseline y; returns the last line's baseline."""
        words, current = [], []
        for text, font in runs:
            for i, piece in enumerate(text.split(" ")):
                if i and current:
                    words.append(current)
                    current = []
                if piece:
                    current.append((piece, font))
        if current:
            words.append(current)

        def width(word):
            return sum(font.text_length(t.replace(" ", " "), size) for t, font in word)

        cursor, previous_font = x, None
        for word in words:
            space = 0 if previous_font is None else previous_font.text_length(" ", size)
            if previous_font is not None and cursor + space + width(word) > right:
                cursor, space, y = x, 0, y + line_step
            cursor += space
            for text, font in word:
                cursor = self.text(cursor, y, text, font, size, color)
            previous_font = word[-1][1]
        return y

    def heading(self, y, text):
        size = 13.5
        max_width = RIGHT - TEXT_LEFT
        while BOLD.text_length(text, size) > max_width:
            size -= 0.25
        self.text(TEXT_LEFT, y, text, BOLD, size, BURGUNDY)
        self.rect(LEFT, y + 8.1, RIGHT, y + 8.8, GOLD)

    def bullets(self, y, items, line_step) -> float:
        """Draws bulleted paragraphs from baseline y; returns the last line's baseline."""
        last = y
        for i, runs in enumerate(items):
            if i:
                y = last + line_step + 4.5
            self.page.draw_circle((50.25, y - 2.9), 1.5, color=None, fill=TEXT)
            last = self.paragraph(BULLET_TEXT_LEFT, y, runs, TEXT, line_step)
        return last


def _draw(page, data: dict, line_step: float) -> float:
    """Draws the whole brochure and returns the bottom edge of what it drew."""
    c = _Canvas(page)
    term = data["term"]
    share = data["down_share"]

    # Header
    c.rect(LEFT, 33.8, RIGHT, 133.5, NAVY)
    c.rect(LEFT, 131.2, RIGHT, 133.5, GOLD)
    c.rect(57.8, 41.2, 94.5, 58.5, BURGUNDY)
    c.rect(94.5, 41.2, 165.0, 58.5, WHITE)
    c.text(64.9, 54, "ARI", BOLD, 11.5, WHITE, letter_spacing=0.75)
    c.text(100.9, 54, "LEASING", BOLD, 11.5, BURGUNDY, letter_spacing=0.75)
    c.right(537.9, 53.2, "Sinpaş Grubu İştirakidir", REGULAR, 9.5, HEADER_MUTED)
    c.text(57.4, 82.5, "Liste Fiyatınızı Kırmadan Değerinde Satın", BOLD, 18.5, LIGHT_GOLD)
    c.paragraph(
        57.4,
        102.8,
        [(f"Gayrimenkul Satıcıları İçin Bilgilendirme — Yaklaşık {share} Peşin + {term} Ay "
          "Kurumsal Ödeme Güvencesi", BOLD)],
        WHITE,
        15.7,
        right=537.4,
    )

    y = c.paragraph(
        TEXT_LEFT,
        153,
        [
            ("Piyasa durgunluğunda gayrimenkulünüzün fiyatını düşürmek veya değerinin çok altında "
             "peşin tekliflere razı olmak zorunda kalmayın. Sinpaş Grubu iştiraki ve BDDK lisanslı ", REGULAR),
            ("Arı Leasing", BOLD),
            (" güvencesiyle ", REGULAR),
            ("liste fiyatınızı koruyarak", BOLD),
            (f" satış bedelinin {data['down_share_object']} tapu devrinde peşin alın, kalan "
             f"{data['rest_share_object']} {term} ay boyunca eşit taksitlerle kurumsal ödeme taahhüdü "
             "altında tahsil edin.", REGULAR),
        ],
        TEXT,
        line_step,
    )

    # Why Arı Leasing
    y += 24.7
    c.heading(y, "Neden Arı Leasing ile Satmalısınız?")
    y = c.bullets(
        y + 27,
        [
            [("Liste Fiyatınızı Korursunuz:", BOLD),
             (" Hızlı satış için fiyat kırmanıza gerek kalmaz; gayrimenkulünüzün liste fiyatı üzerinden "
              f"{share} peşin ve kalanı {term} eşit taksit şeklinde ödeme planı oluşturulur.", REGULAR)],
            [(f"{share} Peşin Nakit Gücü:", BOLD),
             (" Tapu devri gerçekleştiği anda peşinat tutarını (satıcıya ait tapu harcı mahsup edilerek) "
              "peşin olarak hesabınızda görürsünüz. Bu tutar KDV dahildir ve ilave olarak KDV ödemesi "
              "yapılmaz.", REGULAR)],
            [("BDDK Lisanslı Kurumsal Muhatap:", BOLD),
             (" Alıcının taksitlerini takip etmekle uğraşmazsınız; sözleşme ve ödeme muhatabınız "
              "doğrudan Arı Leasing’dir.", REGULAR)],
            [("Nakit Akışı Örtüştürme ve Yeni Yatırım İmkânı:", BOLD),
             (" Arı Leasing üzerinden gerçekleşen satıştan elde edeceğiniz peşinat ve "
              f"{term} aylık düzenli taksit gelirlerini, yine Arı Leasing aracılığıyla finanse "
              "edebileceğiniz yeni bir konut, ticari gayrimenkul, taşıt veya makine-ekipman alımlarının "
              "taksitleriyle örtüştürebilirsiniz.", REGULAR)],
        ],
        line_step,
    )

    # Payment table
    y += 24.7
    c.heading(y, f"Satıcı Ödeme ve Net Kazanç Tablosu ({_fmt(data['list_price'])} TL Liste Fiyatı Örneği)")
    y = c.bullets(
        y + 26.3,
        [
            [(f"Satıcıya {_tl(data['down_payment'])} peşin ödemeden", BOLD),
             (f" %2 tapu harcı düşülür ve {_tl(data['net_down_payment'])} ödenir. Kalan tutar "
              f"{_tl(data['installment'])} × {term} ay Aylık Taksit (KDV Dahil) olarak ", REGULAR),
             (f"toplam {_tl(data['net_total'])} ödenir.", BOLD)],
            [("Vergi mükellefleri için bu ödemeler faturaya malın fiyatı, vade farkı ve KDV olarak "
              "ayrıştırılır. Konut için %10 ve ticari gayrimenkuller için %20 KDV hesaplanır. Kalan tutar "
              f"%{_percent_number(data['rate'])} leasing oranı dikkate alınarak malın fiyatı ve vade farkı "
              "olarak ayrıştırılır.", REGULAR)],
            [("Vergi mükellefi olmayan satıcılar gider pusulası ile ödemelerini KDV’siz ve stopajsız "
              "olarak alırlar.", REGULAR)],
        ],
        line_step,
    )

    # FAQ
    y += 24.8
    c.heading(y, "Sıkça Sorulan Sorular")
    y = c.bullets(
        y + 26.2,
        [
            [("Tapuyu devrettikten sonra kalan alacağım nasıl korunuyor?", BOLD),
             (" Tapu devri karşılığında BDDK denetimindeki Arı Leasing ile resmi tedarik sözleşmesi "
              "imzalanır ve düzenli ödeme yapılır. Kalan alacak için ipotek tesisi istenmesi halinde, "
              f"satış bedelinin %2’si kadar işlem bedeli ({_tl(data['mortgage_fee'])}) alınır.", REGULAR)],
            [("Alıcı ödemelerini aksatırsa benim taksitlerim etkilenir mi?", BOLD),
             (" Hayır. Arı Leasing mülkiyeti kendi üzerine alır ve sizin ödeme planınız son alıcının "
              "performansından bağımsız olarak işler.", REGULAR)],
        ],
        line_step,
    )

    # Contact box
    top = y + 12
    c.rect(LEFT, top, RIGHT, top + 68.3, NAVY)
    c.rect(LEFT, top, RIGHT, top + 2.3, GOLD)
    separator = "  |  "
    c.runs(54.4, top + 18, [
        ("Arı Finansal Kiralama A.Ş.", BOLD, LIGHT_GOLD),
        (f" (Sinpaş Grubu İştirakidir){separator}", REGULAR, WHITE),
        ("Çağrı Merkezi:", BOLD, LIGHT_GOLD),
        (f" 444 7680{separator}", REGULAR, WHITE),
        ("E-posta:", BOLD, LIGHT_GOLD),
    ], 9.5)
    c.runs(54.4, top + 31.6, [
        (f"operasyon@arileasing.com.tr{separator}", REGULAR, WHITE),
        ("Web:", BOLD, LIGHT_GOLD),
        (" arileasing.com.tr", REGULAR, WHITE),
    ], 9.5)
    c.runs(54.4, top + 44.3, [
        ("Mobil Uygulama:", BOLD, LIGHT_GOLD),
        (" Google Play & App Store— ", REGULAR, WHITE),
        ("Arı Leasing Emlak", ITALIC, WHITE),
    ], 9.5)
    c.text(54.4, top + 57.8,
           "Bu doküman bilgilendirme amaçlıdır. Kesin koşullar ve ödeme planı imzalanacak sözleşme "
           "hükümlerine tabidir.", REGULAR, 9, FOOTER_MUTED)

    # Page footer
    rule_y = top + 72.8
    c.rect(LEFT, rule_y, RIGHT, rule_y + 0.8, RULE)
    c.text(45.4, rule_y + 19.5, "Arı Leasing — Gayrimenkul Satıcıları İçin Bilgilendirme", REGULAR, 8.5, CAPTION)
    c.right(549.9, rule_y + 19.5, "Page 1 of 1", REGULAR, 8.5, CAPTION)
    return rule_y + 22


def generate_seller_brochure_jpeg(
    price: float, down_payment: float, term_months: int, monthly_rate_percent: float, dpi: int = 300
) -> bytes:
    data = compute(price, down_payment, term_months, monthly_rate_percent)

    # Longer numbers can push a paragraph onto an extra line; tighten the line spacing until
    # everything fits on the single page. 16.5pt is the design's own spacing.
    for line_step in (16.5, 16.0, 15.5, 15.0, 14.5):
        doc = fitz.open()
        page = doc.new_page(width=PAGE_WIDTH, height=PAGE_HEIGHT)
        bottom = _draw(page, data, line_step)
        if bottom <= PAGE_HEIGHT - 8 or line_step == 14.5:
            break
        doc.close()

    try:
        zoom = dpi / 72.0
        pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom))
        return pix.tobytes("jpeg", jpg_quality=92)
    finally:
        doc.close()
