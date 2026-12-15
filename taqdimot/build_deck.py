"""ZarKitob taqdimotini yaratadi (python-pptx).

Ishga tushirish:  python build_deck.py
Natija:          ZarKitob_taqdimot.pptx (shu papkada)
"""
import copy
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.util import Emu, Inches, Pt

HERE = Path(__file__).resolve().parent
IMG = HERE / "rasmlar"
OUT = HERE / "ZarKitob_taqdimot.pptx"

# ------------------------------------------------------------------ Brend ranglari
DARK = "0B3F37"     # to'q yashil — asosiy (dominant)
TEAL = "0E6B5C"
TEAL2 = "13917C"
GOLD = "C9772F"     # "Zar" — oltin urg'u
GOLD_L = "FFD27A"
TERRA = "D9653B"
INK = "1C1917"
MUTED = "5F5A55"
TINT = "EEF5F2"     # kartochkalar foni (yashilga moyil oq)
WHITE = "FFFFFF"

HEAD_FONT = "Cambria"
BODY_FONT = "Calibri"

THEME_COLORS = {
    "dk1": INK, "lt1": WHITE, "dk2": DARK, "lt2": TINT,
    "accent1": TEAL, "accent2": GOLD, "accent3": TERRA, "accent4": TEAL2,
    "accent5": "8C6D4F", "accent6": "3B6FD8", "hlink": TEAL, "folHlink": "7C2D5B",
}

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"


def rgb(hex_):
    return RGBColor.from_string(hex_)


# ------------------------------------------------------------------ Mavzu (theme)
def apply_theme(prs):
    """Mavzu ranglari va shriftlarini ZarKitob brendiga o'zgartiradi."""
    master = prs.slide_master
    theme_part = master.part.part_related_by(RT.THEME)
    root = etree.fromstring(theme_part.blob)
    ns = {"a": A}
    root.set("name", "ZarKitob")
    scheme = root.find(".//a:clrScheme", ns)
    scheme.set("name", "ZarKitob")
    for key, val in THEME_COLORS.items():
        el = scheme.find(f"a:{key}", ns)
        for child in list(el):
            el.remove(child)
        etree.SubElement(el, f"{{{A}}}srgbClr", val=val)
    fonts = root.find(".//a:fontScheme", ns)
    fonts.set("name", "ZarKitob")
    fonts.find("a:majorFont/a:latin", ns).set("typeface", HEAD_FONT)
    fonts.find("a:minorFont/a:latin", ns).set("typeface", BODY_FONT)
    theme_part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)

    # Sarlavha uslubi: chapga tekislangan, qalin, to'q yashil
    title_style = master.element.find(f".//{{{P}}}titleStyle/{{{A}}}lvl1pPr")
    title_style.set("algn", "l")
    rpr = title_style.find(f"{{{A}}}defRPr")
    rpr.set("sz", "3600")
    rpr.set("b", "1")
    for child in list(rpr):
        if child.tag == f"{{{A}}}solidFill":
            rpr.remove(child)
    fill = etree.Element(f"{{{A}}}solidFill")
    etree.SubElement(fill, f"{{{A}}}schemeClr", val="tx2")
    rpr.insert(0, fill)


def place_title(layout_or_master, x, y, w, h):
    for ph in layout_or_master.placeholders:
        if ph.placeholder_format.type is not None and "TITLE" in str(ph.placeholder_format.type):
            ph.left, ph.top, ph.width, ph.height = x, y, w, h
            ph.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE


# ------------------------------------------------------------------ Yordamchilar
def box(slide, x, y, w, h, fill=TINT, radius=0.08, name=None, line=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.adjustments[0] = radius
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    if line:
        shp.line.color.rgb = rgb(line)
        shp.line.width = Pt(1)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    if name:
        shp.name = name
    return shp


def circle(slide, x, y, d, fill, label, size=20, color=WHITE, name=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    shp.fill.solid()
    shp.fill.fore_color.rgb = rgb(fill)
    shp.line.fill.background()
    shp.shadow.inherit = False
    tf = shp.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size = Pt(size)
    r.font.bold = True
    r.font.name = HEAD_FONT
    r.font.color.rgb = rgb(color)
    if name:
        shp.name = name
    return shp


def text(slide, x, y, w, h, runs, size=16, color=INK, bold=False, font=None, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, margin=0, name=None, spacing_after=0, line_spacing=None):
    """runs: str | list[paragraph], paragraph = str | list[(text, {opts})]."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = anchor
    paragraphs = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if spacing_after:
            p.space_after = Pt(spacing_after)
        if line_spacing:
            p.line_spacing = line_spacing
        parts = [(para, {})] if isinstance(para, str) else para
        for t, opts in parts:
            r = p.add_run()
            r.text = t
            f = r.font
            f.size = Pt(opts.get("size", size))
            f.bold = opts.get("bold", bold)
            f.italic = opts.get("italic", italic)
            f.color.rgb = rgb(opts.get("color", color))
            fnt = opts.get("font", font)
            if fnt:
                f.name = fnt
    if name:
        tb.name = name
    return tb


def bullets(slide, x, y, w, h, items, size=16, color=INK, gap=10, name=None):
    """Haqiqiy (PowerPoint) belgili ro'yxat."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(gap)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(Emu(Inches(0.28))))
        pPr.set("indent", str(-Emu(Inches(0.28))))
        buClr = etree.SubElement(pPr, f"{{{A}}}buClr")
        etree.SubElement(buClr, f"{{{A}}}srgbClr", val=GOLD)
        etree.SubElement(pPr, f"{{{A}}}buFont", typeface="Arial")
        etree.SubElement(pPr, f"{{{A}}}buChar", char="•")
        head, _, rest = item.partition(" — ")
        if rest:
            r = p.add_run()
            r.text = head + " — "
            r.font.bold = True
            r.font.size = Pt(size)
            r.font.color.rgb = rgb(DARK)
            r2 = p.add_run()
            r2.text = rest
            r2.font.size = Pt(size)
            r2.font.color.rgb = rgb(color)
        else:
            r = p.add_run()
            r.text = item
            r.font.size = Pt(size)
            r.font.color.rgb = rgb(color)
    if name:
        tb.name = name
    return tb


def screenshot(slide, path, x, y, w, crop_bottom=0.0, name=None, crop_top=0.0):
    """Skrinshot: nozik soya o'rnida siljigan fon kartochka + yupqa chegara."""
    from PIL import Image

    with Image.open(path) as im:
        iw, ih = im.size
    visible_h = ih * (1 - crop_bottom - crop_top)
    h = w * visible_h / iw
    box(slide, x + 0.08, y + 0.1, w, h, fill="D5E3DE", radius=0.03, name=(name or "Rasm") + " soyasi")
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w), Inches(h))
    if crop_bottom:
        pic.crop_bottom = crop_bottom
    if crop_top:
        pic.crop_top = crop_top
    pic.line.color.rgb = rgb("D5DDD9")
    pic.line.width = Pt(0.75)
    if name:
        pic.name = name
    return pic, h


def set_bg(slide, hex_):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = rgb(hex_)


def new_slide(prs, layout, title=None):
    s = prs.slides.add_slide(layout)
    if title is not None:
        s.shapes.title.text = title
    return s


# ------------------------------------------------------------------ Taqdimot
def build():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    apply_theme(prs)
    props = prs.core_properties
    props.title = "ZarKitob — kutubxona tizimi"
    props.author = "ZarKitob"
    props.subject = "Loyiha taqdimoti"

    title_only = prs.slide_layouts[5]
    blank = prs.slide_layouts[6]
    place_title(prs.slide_master, Inches(0.6), Inches(0.4), Inches(12.1), Inches(0.9))
    place_title(title_only, Inches(0.6), Inches(0.4), Inches(12.1), Inches(0.9))

    # 1 ---------------------------------------------------------------- Muqova
    s = new_slide(prs, blank)
    set_bg(s, DARK)
    s.shapes.add_picture(str(IMG / "logo-belgi.png"), Inches(0.8), Inches(1.05), Inches(1.35), Inches(1.35)).name = "Logotip"
    text(s, 0.8, 2.6, 6.2, 1.2, [[("Zar", {"color": GOLD_L}), ("Kitob", {"color": WHITE})]],
         size=66, bold=True, font=HEAD_FONT, name="Nomi")
    text(s, 0.8, 3.85, 5.9, 1.0, "Kutubxona fondi va kitoblar harakatini boshqarish tizimi",
         size=22, color="D7E7E2", name="Kichik sarlavha", line_spacing=1.05)
    text(s, 0.8, 5.0, 5.9, 0.5, "Kitobni toping — kimda ekanini biling",
         size=18, color=GOLD_L, italic=True, font=HEAD_FONT, name="Shior")
    text(s, 0.8, 6.55, 6.0, 0.4, "Python · Django · 2026", size=12, color="9FC2B9", name="Pastki yozuv")
    screenshot(s, IMG / "bosh-sahifa.png", 7.0, 1.55, 5.75, name="Bosh sahifa skrinshoti")
    s.notes_slide.notes_text_frame.text = (
        "ZarKitob — kutubxona fondini elektron katalogga aylantiradigan va har bir kitob hozir kimda "
        "ekanini ko'rsatadigan veb-tizim. Nomi Zarafshon va 'kitob' so'zlaridan olingan."
    )

    # 2 ---------------------------------------------------------------- Muammo
    s = new_slide(prs, title_only, "Muammo: kitob qayerda — hech kim bilmaydi")
    problems = [
        ("1", "Qog'oz va Excel daftarlar", "15 mingdan ortiq nusxa daftarlarda yuritiladi. Kerakli kitobni topish uchun vaqt ketadi."),
        ("2", "Kitob tugasa — boshi berk", "Nusxa qolmasa, uni kim olgani va qachon qaytarishi noma'lum. O'quvchi quruq qo'l bilan qaytadi."),
        ("3", "Nazorat yo'q", "Kim bergani, qachon qaytgani va muddati o'tganlar haqida yagona ma'lumot yo'q."),
    ]
    for i, (num, head, desc) in enumerate(problems):
        x = 0.6 + i * 4.1
        box(s, x, 1.75, 3.8, 4.2, name=f"Muammo {num} kartochkasi")
        circle(s, x + 0.4, 2.15, 0.8, TERRA, num, size=24, name=f"Muammo {num} raqami")
        text(s, x + 0.4, 3.2, 3.0, 0.9, head, size=22, bold=True, color=DARK, font=HEAD_FONT, name=f"Muammo {num} sarlavhasi")
        text(s, x + 0.4, 4.15, 3.05, 1.6, desc, size=16, color=MUTED, name=f"Muammo {num} matni", line_spacing=1.1)
    text(s, 0.6, 6.35, 12.1, 0.5,
         [[("Natija: ", {"bold": True, "color": TERRA}), ("o'quvchi vaqt yo'qotadi, kutubxonachi esa kitoblarni qo'lda qidiradi.", {})]],
         size=16, color=INK, name="Xulosa")
    s.notes_slide.notes_text_frame.text = "Hozirgi holat: inventar daftar Excel faylda, kitob harakati qayd etilmaydi."

    # 3 ---------------------------------------------------------------- Yechim
    s = new_slide(prs, title_only, "Yechim: ZarKitob — yagona elektron katalog")
    feats = [
        ("Elektron katalog", "Nomi, muallifi yoki inventar raqami bo'yicha bir zumda qidirish; bo'lim, til va alifbo filtrlari."),
        ("Kitob kimda?", "Nusxa qolmasa, uni kimlar olgani, qaysi inventar raqamli nusxa va muddati ko'rinadi."),
        ("Kutubxonachi tasdig'i", "Kitobni kutubxonachi beradi: aniq nusxani inventar raqami bo'yicha tanlaydi."),
        ("Email eslatmalar", "Ro'yxatdan o'tish kodi va qaytarish muddati eslatmalari Gmail orqali keladi."),
    ]
    for i, (head, desc) in enumerate(feats):
        col, row = i % 2, i // 2
        x, y = 0.6 + col * 6.15, 1.7 + row * 2.6
        box(s, x, y, 5.95, 2.3, name=f"Imkoniyat {i + 1}")
        circle(s, x + 0.35, y + 0.4, 0.75, TEAL, str(i + 1), size=22, name=f"Imkoniyat {i + 1} raqami")
        text(s, x + 1.35, y + 0.38, 4.3, 0.55, head, size=22, bold=True, color=DARK, font=HEAD_FONT, name=f"Imkoniyat {i + 1} sarlavhasi")
        text(s, x + 1.35, y + 0.98, 4.35, 1.2, desc, size=16, color=MUTED, name=f"Imkoniyat {i + 1} matni", line_spacing=1.1)
    s.notes_slide.notes_text_frame.text = "To'rtta asosiy imkoniyat — har biri keyingi slaydlarda ko'rsatiladi."

    # 4 ---------------------------------------------------------------- Raqamlar
    s = new_slide(prs, title_only, "Fond raqamlarda: 15 485 nusxa bitta bazada")
    stats = [("1 620", "noyob kitob"), ("15 485", "nusxa (inventar)"), ("1 044", "muallif"), ("7", "bo'lim")]
    for i, (val, lab) in enumerate(stats):
        x = 0.6 + i * 3.075
        box(s, x, 1.55, 2.85, 1.35, name=f"Ko'rsatkich {i + 1}")
        text(s, x + 0.3, 1.62, 2.4, 0.8, val, size=40, bold=True, color=TEAL if i != 1 else GOLD, font=HEAD_FONT, name=f"Ko'rsatkich {i + 1} qiymati")
        text(s, x + 0.3, 2.38, 2.4, 0.4, lab, size=14, color=MUTED, name=f"Ko'rsatkich {i + 1} nomi")

    sections = [
        ("Ijtimoiy-siyosiy (KHM)", 171), ("Sovg'a adabiyotlar (1)", 291), ("Sovg'a adabiyotlar (KHM)", 392),
        ("Ijtimoiy-siyosiy va badiiy", 861), ("Tibbiyot kolleji: ingliz tili", 2115),
        ("Umumkasbiy va maxsus fan", 4321), ("Darsliklar (inventar daftari)", 7334),
    ]
    cd = CategoryChartData()
    cd.categories = [n for n, _ in sections]
    cd.add_series("Nusxalar", [v for _, v in sections])
    gf = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.6), Inches(3.2), Inches(7.6), Inches(3.95), cd)
    gf.name = "Bo'limlar bo'yicha nusxalar diagrammasi"
    ch = gf.chart
    ch.has_legend = False
    ch.has_title = True
    ch.chart_title.text_frame.text = "Bo'limlar bo'yicha nusxalar"
    tp = ch.chart_title.text_frame.paragraphs[0]
    tp.runs[0].font.size = Pt(14)
    tp.runs[0].font.bold = True
    tp.runs[0].font.color.rgb = rgb(DARK)
    plot = ch.plots[0]
    plot.gap_width = 45
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.size = Pt(11)
    dl.font.color.rgb = rgb(INK)
    dl.number_format = '# ##0'
    dl.number_format_is_linked = False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    ser = plot.series[0]
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = rgb(TEAL)
    ser.points[len(sections) - 1].format.fill.solid()
    ser.points[len(sections) - 1].format.fill.fore_color.rgb = rgb(GOLD)
    ch.category_axis.tick_labels.font.size = Pt(11)
    ch.category_axis.tick_labels.font.color.rgb = rgb(MUTED)
    ch.category_axis.format.line.color.rgb = rgb("D5DDD9")
    va = ch.value_axis
    va.visible = False
    va.has_major_gridlines = False
    va.maximum_scale = 8800

    langs = [("O'zbek", 12479), ("Rus", 1668), ("Ingliz", 1038), ("Ko'rsatilmagan", 300)]
    cd2 = CategoryChartData()
    cd2.categories = [n for n, _ in langs]
    cd2.add_series("Nusxalar", [v for _, v in langs])
    gf2 = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(8.5), Inches(3.2), Inches(4.25), Inches(3.95), cd2)
    gf2.name = "Tillar bo'yicha diagramma"
    ch2 = gf2.chart
    ch2.has_title = True
    ch2.chart_title.text_frame.text = "Tillar bo'yicha"
    tp2 = ch2.chart_title.text_frame.paragraphs[0]
    tp2.runs[0].font.size = Pt(14)
    tp2.runs[0].font.bold = True
    tp2.runs[0].font.color.rgb = rgb(DARK)
    ch2.has_legend = True
    ch2.legend.position = XL_LEGEND_POSITION.RIGHT
    ch2.legend.include_in_layout = False
    ch2.legend.font.size = Pt(11)
    ch2.legend.font.color.rgb = rgb(MUTED)
    p2 = ch2.plots[0]
    p2.has_data_labels = True
    p2.data_labels.show_percentage = True
    p2.data_labels.show_value = False
    p2.data_labels.number_format = "0%"
    p2.data_labels.number_format_is_linked = False
    p2.data_labels.font.size = Pt(11)
    p2.data_labels.font.bold = True
    p2.data_labels.font.color.rgb = rgb(WHITE)
    for idx, col in enumerate([TEAL, GOLD, TERRA, "A8B5B0"]):
        pt = p2.series[0].points[idx]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = rgb(col)
    # Teshik kattaligi
    hole = p2._element.find(f"{{{A.replace('main', 'chart')}}}holeSize")
    s.notes_slide.notes_text_frame.text = (
        "Excel fayldagi 'Лист2' varag'i to'liq import qilindi: har bir qator — bitta nusxa. "
        "Narx ustuni ataylab bazaga yozilmadi."
    )

    # 5 ---------------------------------------------------------------- Katalog
    s = new_slide(prs, title_only, "Katalog: kerakli kitob bir necha soniyada")
    bullets(s, 0.6, 1.75, 5.2, 4.8, [
        "Qidiruv — kitob nomi, muallif yoki inventar raqami bo'yicha",
        "Kirill va lotin — katta-kichik harfdan qat'i nazar topadi",
        "Filtrlar — bo'lim, til, adib, faqat mavjud kitoblar",
        "Alifbo — lotin va o'zbek kirill harflari bo'yicha",
        "Holat — har bir kartochkada nechta nusxa bo'shligi",
    ], size=17, gap=22, name="Katalog imkoniyatlari")
    screenshot(s, IMG / "katalog.png", 6.3, 1.6, 6.4, crop_bottom=0.3, name="Katalog skrinshoti")
    s.notes_slide.notes_text_frame.text = "Bosh sahifa: qidiruv banneri, statistika, filtrlar va kitob kartochkalari."

    # 6 ---------------------------------------------------------------- Kitob kimda
    s = new_slide(prs, title_only, "Kitob qolmasa ham — kimda ekanini ko'rasiz")
    screenshot(s, IMG / "kitob-kimda.png", 0.6, 1.6, 7.3, crop_top=0.365, crop_bottom=0.125,
               name="Kitob sahifasi skrinshoti: kimda va inventar raqamlari")
    box(s, 8.35, 1.6, 4.4, 4.95, fill=DARK, name="Asosiy g'oya kartochkasi")
    text(s, 8.7, 1.9, 3.8, 1.6, "Asosiy g'oya", size=14, color=GOLD_L, bold=True, name="Asosiy g'oya yorlig'i")
    text(s, 8.7, 2.3, 3.8, 1.9, "Kitob tugagan bo'lsa, o'quvchi uni kimdan va qachon kutishini darhol biladi.",
         size=20, color=WHITE, font=HEAD_FONT, name="Asosiy g'oya matni", line_spacing=1.1)
    bullets(s, 8.7, 3.95, 3.8, 2.5, [
        "Foydalanuvchi ismi va guruhi",
        "Qaysi inventar raqamli nusxa unda",
        "Olgan sanasi va topshirish muddati",
        "Har bir nusxa: kutubxonada yoki kimda",
    ], size=15, color="D7E7E2", gap=8, name="Ko'rsatiladigan ma'lumotlar")
    s.notes_slide.notes_text_frame.text = "Loyihaning asosiy maqsadi aynan shu: kitob qolmaganda uni kimlar olganini ko'rsatish."

    # 7 ---------------------------------------------------------------- Rollar
    s = new_slide(prs, title_only, "Uchta rol — har biriga o'z imkoniyati")
    roles = [
        ("O'quvchi", TEAL, "Ro'yxatdan o'tishda qaysi guruhda o'qishi so'raladi. Kitob so'raydi, qaytaradi, tarixini ko'radi."),
        ("O'qituvchi", TEAL2, "O'quvchi kabi kitob oladi va qaytaradi. Guruh so'ralmaydi."),
        ("Kutubxonachi", GOLD, "Rolni admin tasdiqlaydi. Kitob beradi, muddat belgilaydi, qaytgan kitobni qabul qiladi."),
    ]
    for i, (name_, col, desc) in enumerate(roles):
        x = 0.6 + i * 4.1
        box(s, x, 1.65, 3.8, 2.75, name=f"Rol: {name_}")
        circle(s, x + 0.35, 1.95, 0.75, col, str(i + 1), size=24, name=f"Rol belgisi: {name_}")
        text(s, x + 1.3, 2.05, 2.4, 0.55, name_, size=22, bold=True, color=DARK, font=HEAD_FONT, name=f"Rol nomi: {name_}")
        text(s, x + 0.35, 2.95, 3.15, 1.35, desc, size=15, color=MUTED, name=f"Rol tavsifi: {name_}", line_spacing=1.1)
    text(s, 0.6, 4.9, 12.1, 0.45, "Ro'yxatdan o'tish", size=20, bold=True, color=DARK, font=HEAD_FONT, name="Ro'yxatdan o'tish sarlavhasi")
    steps = ["Ism, email, telefon, rol", "Emailga 6 xonali kod", "Kod tasdiqlanadi — hisob faol"]
    for i, st in enumerate(steps):
        x = 0.6 + i * 4.1
        box(s, x, 5.5, 3.55, 0.85, fill=WHITE, line="BFD3CC", radius=0.5, name=f"Qadam {i + 1}")
        text(s, x + 0.25, 5.5, 3.1, 0.85, [[(f"{i + 1}. ", {"bold": True, "color": GOLD}), (st, {})]],
             size=16, color=INK, anchor=MSO_ANCHOR.MIDDLE, name=f"Qadam {i + 1} matni")
        if i < 2:
            text(s, x + 3.6, 5.5, 0.45, 0.85, "→", size=22, color=TEAL, align=PP_ALIGN.CENTER,
                 anchor=MSO_ANCHOR.MIDDLE, name=f"Strelka {i + 1}")
    s.notes_slide.notes_text_frame.text = "Hozircha kod emailga emas, server konsoliga chiqadi; admin panelda ham ko'rinadi."

    # 8 ---------------------------------------------------------------- Jarayon
    s = new_slide(prs, title_only, "Kitob olish va qaytarish: 4 qadam")
    flow = [
        ("So'rov", "O'quvchi «Kitobni olish so'rovi» tugmasini bosadi. Nusxa band qilinadi.", "Foydalanuvchi"),
        ("Berish", "Kutubxonachi nusxani (inventar №), olish vaqti va muddatni tanlaydi.", "Kutubxonachi"),
        ("Qaytarish so'rovi", "O'quvchi so'rov yuboradi va kitobni topshiradi.", "Foydalanuvchi"),
        ("Qabul qilish", "Kutubxonachi tasdiqlaydi — nusxa yana bo'sh.", "Kutubxonachi"),
    ]
    for i, (head, desc, who) in enumerate(flow):
        x = 0.6 + i * 3.1
        circle(s, x + 1.05, 1.8, 0.95, GOLD if who == "Kutubxonachi" else TEAL, str(i + 1), size=28, name=f"Qadam {i + 1} raqami")
        if i < 3:
            ln = s.shapes.add_connector(1, Inches(x + 2.15), Inches(2.275), Inches(x + 3.95), Inches(2.275))
            ln.line.color.rgb = rgb("BFD3CC")
            ln.line.width = Pt(2)
            ln.name = f"Bog'lovchi {i + 1}"
        box(s, x, 3.05, 2.9, 3.0, name=f"Qadam {i + 1} kartochkasi")
        text(s, x + 0.25, 3.25, 2.4, 0.4, who.upper(), size=11, bold=True,
             color=GOLD if who == "Kutubxonachi" else TEAL, name=f"Qadam {i + 1} ijrochisi")
        text(s, x + 0.25, 3.62, 2.45, 0.85, head, size=20, bold=True, color=DARK, font=HEAD_FONT, name=f"Qadam {i + 1} sarlavhasi")
        text(s, x + 0.25, 4.4, 2.45, 1.55, desc, size=14, color=MUTED, name=f"Qadam {i + 1} matni", line_spacing=1.1)
    text(s, 0.6, 6.4, 12.1, 0.45,
         [[("Har bir amal saqlanadi: ", {"bold": True, "color": DARK}),
           ("kim bergani, kim qabul qilgani, sanalar va rad etish sababi.", {})]],
         size=15, color=INK, name="Izoh")
    s.notes_slide.notes_text_frame.text = "Rad etish va so'rovni bekor qilish ham mumkin; holatlar admin panelda filtrlanadi."

    # 9 ---------------------------------------------------------------- Kutubxonachi
    s = new_slide(prs, title_only, "Kitob berish: user ma'lumotlari ko'z oldida")
    screenshot(s, IMG / "kitob-berish.png", 5.15, 1.6, 7.6, crop_bottom=0.12, name="Kitob berish sahifasi skrinshoti")
    bullets(s, 0.6, 1.85, 4.2, 4.9, [
        "User kartasi — telefon, email, guruh, qo'lidagi kitoblar",
        "Ishonch belgilari — muddati o'tgan va kechikib qaytargan kitoblar",
        "Inventar raqami — aniq nusxa tanlanadi; ro'yxatda faqat javondagilari",
        "Sanalar — olish vaqti va muddat; tez tanlash: 1 hafta … 3 oy",
        "Panel — inventar raqami bo'yicha ham qidiradi",
    ], size=16, gap=16, name="Kutubxonachi imkoniyatlari")
    s.notes_slide.notes_text_frame.text = (
        "Kutubxonachi berayotgan nusxaning inventar raqamini tanlaydi: ro'yxatda faqat hozir javonda turgan "
        "nusxalar chiqadi. Bitta nusxa bir vaqtda ikki kishida bo'lishiga baza yo'l qo'ymaydi. "
        "Muddat olish sanasidan oldin yoki bir yildan uzoq bo'lsa, tizim xato beradi."
    )

    # 10 --------------------------------------------------------------- Email eslatmalar
    s = new_slide(prs, title_only, "Eslatmalar: muddatni hech kim unutmaydi")
    timeline = [
        ("1", TEAL, "Kitob berildi", "Kutubxonachi topshirish muddatini belgilaydi, masalan 28.12.2026."),
        ("2", GOLD, "Muddatga 2 kun qoldi", "«Muddat yaqinlashdi» xati: kitob, inventar raqami va muddat."),
        ("3", TERRA, "Muddat o'tdi", "«Muddat o'tdi» xati: necha kun kechikkani va qaytarish havolasi."),
    ]
    for i, (num, col, head, desc) in enumerate(timeline):
        y = 1.7 + i * 1.45
        circle(s, 0.6, y, 0.8, col, num, size=24, name=f"Eslatma bosqichi {num}")
        text(s, 1.65, y - 0.02, 4.7, 0.45, head, size=20, bold=True, color=DARK, font=HEAD_FONT,
             name=f"Eslatma bosqichi {num} nomi")
        text(s, 1.65, y + 0.45, 4.7, 0.8, desc, size=15, color=MUTED, name=f"Eslatma bosqichi {num} tavsifi")
    box(s, 0.6, 6.05, 5.85, 0.85, name="Avtomatik yuborish izohi")
    text(s, 0.85, 6.05, 5.45, 0.85,
         [[("Har kuni 09:00 da avtomatik", {"bold": True, "color": DARK}),
           (" · har xat bir marta · Gmail orqali", {})]],
         size=14, color=MUTED, anchor=MSO_ANCHOR.MIDDLE, name="Avtomatik yuborish matni")

    # O'ng tomonda — xat namunasi
    mx, my, mw, mh = 6.95, 1.6, 5.78, 5.3
    box(s, mx + 0.08, my + 0.1, mw, mh, fill="D5E3DE", radius=0.04, name="Xat namunasi soyasi")
    box(s, mx, my, mw, mh, fill=WHITE, line="BFD3CC", radius=0.04, name="Xat namunasi")
    box(s, mx + 0.25, my + 0.25, mw - 0.5, 1.15, fill=TINT, radius=0.1, name="Xat sarlavhasi foni")
    text(s, mx + 0.45, my + 0.3, mw - 0.9, 1.05, [
        [("Kimdan: ", {"bold": True, "color": DARK}), ("ZarKitob <kutubxona@gmail.com>", {})],
        [("Mavzu: ", {"bold": True, "color": DARK}), ("«Астрономия» kitobini qaytarish muddati yaqinlashdi", {})],
    ], size=13, color=INK, anchor=MSO_ANCHOR.MIDDLE, spacing_after=4, name="Xat sarlavhasi")
    text(s, mx + 0.45, my + 1.6, mw - 0.9, 3.5, [
        "Assalomu alaykum, Aziza Karimova!",
        [("«Астрономия» kitobini qaytarish muddati ", {}), ("2 kundan keyin", {"bold": True, "color": TERRA}),
         (" — 16.12.2026 kuni tugaydi.", {})],
        [("Inventar raqami: ", {"bold": True, "color": DARK}), ("2473", {})],
        [("Qaytarish muddati: ", {"bold": True, "color": DARK}), ("16.12.2026", {})],
        "Iltimos, kitobni o'z vaqtida kutubxonaga topshiring.",
        [("Hurmat bilan, ZarKitob kutubxonasi", {"italic": True, "color": MUTED})],
    ], size=14, color=INK, spacing_after=9, name="Xat matni")
    s.notes_slide.notes_text_frame.text = (
        "Eslatmalar Gmail SMTP orqali haqiqiy emailga boradi. Windows vazifasi har kuni soat 9:00 da "
        "send_reminders buyrug'ini ishga tushiradi; kompyuter o'chiq bo'lsa, yoqilgach bajaradi. "
        "Kutubxonachi panelda «Eslatmalarni yuborish» tugmasi bilan darhol yuborishi ham mumkin. "
        "Gmail paroli kodda emas, .env faylida saqlanadi."
    )

    # 11 --------------------------------------------------------------- Texnologiyalar
    s = new_slide(prs, title_only, "Texnologiyalar va sifat")
    tiles = [
        ("Python 3.13 · Django 5.2", "Ishonchli veb-freymvork, tayyor admin panel"),
        ("Gmail orqali email", "Kodlar va eslatmalar haqiqiy pochtaga boradi"),
        ("Excel import", "Bitta buyruq bilan 15 485 qator — narxsiz"),
        ("Zamonaviy dizayn", "Telefon, planshet va tungi rejimga moslashgan"),
        ("Xavfsizlik", "Email tasdiq, rollar; parollar .env faylida"),
        ("23 ta avtomatik test", "Asosiy jarayonlar har o'zgarishda tekshiriladi"),
    ]
    for i, (head, desc) in enumerate(tiles):
        col, row = i % 3, i // 3
        x, y = 0.6 + col * 4.1, 1.7 + row * 2.55
        box(s, x, y, 3.8, 2.25, name=f"Texnologiya {i + 1}")
        circle(s, x + 0.35, y + 0.35, 0.55, TEAL if i % 2 == 0 else GOLD, "✓", size=16, name=f"Belgi {i + 1}")
        text(s, x + 0.35, y + 1.05, 3.2, 0.5, head, size=18, bold=True, color=DARK, font=HEAD_FONT, name=f"Texnologiya {i + 1} nomi")
        text(s, x + 0.35, y + 1.5, 3.2, 0.7, desc, size=14, color=MUTED, name=f"Texnologiya {i + 1} tavsifi")
    s.notes_slide.notes_text_frame.text = "Loyiha bitta kompyuterda ishga tushadi; serverga ko'chirish oson."

    # 12 --------------------------------------------------------------- Keyingi qadamlar
    s = new_slide(prs, title_only, "Keyingi qadamlar")
    nexts = [
        ("Serverga joylash", "Sayt internetda ishlashi uchun hostingga ko'chirish."),
        ("QR / shtrix-kod", "Inventar raqamni skaner qilib, kitobni bir zumda berish."),
        ("Telegram bot", "Eslatmalarni emaildan tashqari Telegram orqali ham yuborish."),
        ("Hisobotlar", "Eng ko'p o'qilgan kitoblar, qarzdorlar ro'yxati, Excel eksport."),
    ]
    for i, (head, desc) in enumerate(nexts):
        y = 1.65 + i * 1.3
        text(s, 0.6, y, 1.0, 1.0, f"0{i + 1}", size=40, bold=True, color=GOLD, font=HEAD_FONT,
             anchor=MSO_ANCHOR.MIDDLE, name=f"Qadam {i + 1} raqami")
        box(s, 1.75, y + 0.05, 10.95, 1.05, name=f"Keyingi qadam {i + 1}")
        text(s, 2.05, y + 0.05, 3.2, 1.05, head, size=20, bold=True, color=DARK, font=HEAD_FONT,
             anchor=MSO_ANCHOR.MIDDLE, name=f"Keyingi qadam {i + 1} nomi")
        text(s, 5.3, y + 0.05, 7.2, 1.05, desc, size=16, color=MUTED, anchor=MSO_ANCHOR.MIDDLE,
             name=f"Keyingi qadam {i + 1} tavsifi")
    s.notes_slide.notes_text_frame.text = (
        "Email va eslatmalar allaqachon tayyor. Ustuvorlik: avval serverga joylash, "
        "keyin QR-kod bilan tez berish."
    )

    # 12 --------------------------------------------------------------- Yakun
    s = new_slide(prs, blank)
    set_bg(s, DARK)
    s.shapes.add_picture(str(IMG / "logo-belgi.png"), Inches(5.92), Inches(1.2), Inches(1.5), Inches(1.5)).name = "Logotip"
    text(s, 1.0, 3.0, 11.33, 1.1, "Rahmat!", size=60, bold=True, color=WHITE, font=HEAD_FONT,
         align=PP_ALIGN.CENTER, name="Rahmat")
    text(s, 1.0, 4.15, 11.33, 0.6, [[("Zar", {"color": GOLD_L, "bold": True}), ("Kitob", {"color": WHITE, "bold": True}),
                                      ("  —  kitobni toping, kimda ekanini biling", {"color": "D7E7E2"})]],
         size=22, font=HEAD_FONT, align=PP_ALIGN.CENTER, name="Shior")
    text(s, 1.0, 5.3, 11.33, 0.5, "Savollaringiz bo'lsa, marhamat", size=16, color="9FC2B9",
         align=PP_ALIGN.CENTER, italic=True, name="Savollar")
    s.notes_slide.notes_text_frame.text = "Jonli namoyish: http://127.0.0.1:8000/ — katalog, kitob sahifasi, kutubxonachi paneli."

    prs.save(OUT)
    print("Saqlandi:", OUT)


if __name__ == "__main__":
    build()
