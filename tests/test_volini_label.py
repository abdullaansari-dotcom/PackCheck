"""Regression for the Volini gel carton (side panel + licence panel): what the report got wrong, and the fixes."""
from app.classify import classify, looks_like_drug
from app.engine import analyze
from app.layout import Line

SIDE = """DICLOFENAC DIETHYLAMINE; LINSEED OIL; METHYL SALICYLATE & MENTHOL GEL
VOLINI
50g
Composition:
Diclofenac Diethylamine IP .......... 1.16% w/w
Linseed Oil BP ......... 3% w/w
Menthol IP ......... 5% w/w
FOR EXTERNAL USE ONLY
Warning - Not For Veterinary Use
For your feedback and queries call Consumer Care Cell, Toll-Free No.: 1800-120-9700,
or e-mail us at: volini@sunpharma.com, Website: www.volini.com"""
LICENCE = """Mfg. Lic. No.: MNB/08/685
Manufactured in India by:
sun pharmaceutical ind. ltd.
Kh. No. 1335-1340, Near EPIP-I
Vill-Bhatoli Kalan, Baddi,
Distt. Solan, H.P. 173205
Registered Trademark
*Clinical study to determine the effect of Volini gel on subjects with acute painful conditions
**IQVIA India Medical Audit MAT Jun'23
(M02A01 NSAIDS, PAIN / ANALGESICS), reflecting estimates of real-world activity for all India market)."""


def run(**kw):
    lines = [Line(t) for t in (SIDE + "\n" + LICENCE).splitlines()]
    return analyze(lines, "auto", from_ocr=True, **kw)


def field(r, name):
    return next(x for x in r.fields if x.field == name)


def test_manufactured_in_india_by_is_a_stated_role_and_the_name_follows_it():
    m = field(run(), "manufacturer")
    assert m.status == "PASS", m.detail
    assert run().product_info["business_name"]["text"].lower().startswith("sun pharmaceutical")


def test_audit_footnote_date_is_not_a_manufacture_date():
    d = field(run(), "mfg_date")
    assert d.status == "REVIEW" and "Jun" not in (d.detected_text or "")


def test_product_name_is_the_gel_not_the_linseed_oil_ingredient():
    g = field(run(ai_fields={"product_name": "DICLOFENAC DIETHYLAMINE; LINSEED OIL; METHYL SALICYLATE & MENTHOL GEL"}),
              "generic_name")
    assert g.status == "PASS" and "GEL" in g.detected_text.upper()
    # without the AI, the keyword list still knows 'gel' as a product word
    assert field(run(), "generic_name").status == "PASS"


def test_no_price_on_these_two_faces_goes_to_review():
    assert field(run(), "mrp").status == "REVIEW"


def test_a_medicine_gets_a_notice_but_is_never_exempted_by_guess():
    c = run().classification
    assert c["notice"] and "Scheduled drug" in c["notice"]
    assert run().category != "scheduled_drug" and run().exemption is None
    assert looks_like_drug(SIDE) and not looks_like_drug("ALOO BHUJIA SEV\nNet Wt. 200 g\nIngredients: Potato")
