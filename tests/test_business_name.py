from app.extract import clean_business_name


def test_clean_strips_address_label_prefixes():
    assert clean_business_name("Regd. Office: ORIGAMI CELLULO Pvt. Ltd.,") == "ORIGAMI CELLULO Pvt. Ltd"
    assert clean_business_name("Registered Office - Acme Foods Pvt Ltd") == "Acme Foods Pvt Ltd"
    assert clean_business_name("Address: Hillgrove Tea Co.") == "Hillgrove Tea Co"
    assert clean_business_name("ORIGAMI CELLULO Pvt. Ltd") == "ORIGAMI CELLULO Pvt. Ltd"
