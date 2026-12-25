import pytest

from laptopiq.data.describe import describe, family, traits

ROW = {
    "model": "Acme One 14", "brand": "Acme", "cpu_name": "AMD Ryzen 5 7530U",
    "gpu": "AMD Radeon Graphics", "gpu_type": "integrated", "ram_gb": 16.0, "storage_gb": 1024.0,
    "screen_inches": 14.0, "weight_kg": 1.3, "os": "dos", "battery_wh": None,
    "refresh_hz": None, "touchscreen": None,
}


def test_description_states_known_specs_and_omits_unknown_ones():
    text = describe(ROW)
    for expected in ("14-inch", "AMD Ryzen 5 7530U", "16 GB RAM", "1 TB", "1.3 kg", "no Windows"):
        assert expected in text
    for absent in ("Battery", "Hz", "touch", "None", "nan", "video memory"):
        assert absent not in text


def test_unknown_specs_never_create_traits():
    assert traits({"weight_kg": float("nan"), "gpu_type": None}) == []
    assert traits(ROW) == ["lightweight and portable", "integrated graphics", "large storage"]


@pytest.mark.parametrize(("model", "expected"), [
    ("Asus VivoBook Go 15 OLED (E1504FA-LK545WS)", "Asus VivoBook Go 15 OLED"),
    ("HP Victus 15-fb0122AX (81H56PA)", "HP Victus 15"),
    ("HP 15s-dy3501TU (5S7P8PA)", "HP 15s"),
    ("Dell Inspiron 15 15 5567 (A563501HIN9)", "Dell Inspiron 15 5567"),
    ("Acer Aspire 5 A515-58GM (UN.KW1SI.002)", "Acer Aspire 5"),
    ("Lenovo Legion Slim 5 16APH8 (82Y9009KIN)", "Lenovo Legion Slim 5"),
    ("Lenovo ThinkPad X1 Carbon Gen 11 (21HMS2U100)", "Lenovo ThinkPad X1 Carbon Gen 11"),
    ("Asus VivoBook 14X OLED 14X OLED K3405VCB-KM541WS", "Asus VivoBook 14X OLED"),
    ("Asus GL704GM-DH74", "Asus GL704GM-DH74"),
])
def test_family(model, expected):
    assert family(model) == expected
