import pytest

from laptopiq.data import parsers as p


@pytest.mark.parametrize(("text", "expected"), [
    ("Intel Core i7-1165G7 4c/8t 4 x 2.8 GHz", "Core i7"),
    ("Intel Core i5 - 10310U (10th Gen) 1.7 Ghz", "Core i5"),
    ("Intel Core i7 (11th Gen)", "Core i7"),
    ("Intel Core Ultra 7 - 155U 4.8 Ghz", "Core Ultra 7"),
    ("Intel Core 3 100U", "Core 3"),
    ("AMD Dual Core Ryzen 3-3250U 3.1 Ghz", "Ryzen 3"),
    ("AMD Ryzen 5 PRO 2500U 4c/8t", "Ryzen 5"),
    ("AMD Ryzen AI 7 340", "Ryzen AI 7"),
    ("Apple M3 Pro", "M3"),
    ("Qualcomm Snapdragon X Plus X1P-64-100", "Snapdragon X"),
    ("something else", None),
    (None, None),
])
def test_cpu_family(text, expected):
    assert p.cpu_family(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("AMD Ryzen 5 PRO 2500U 4c/8t 4 x 2 - 3.6 GHz, Zen", "AMD Ryzen 5 PRO 2500U"),
    ("AMD Hexa Core Ryzen 5 - 7530U 4.5 Ghz Integrated SoC", "AMD Ryzen 5 7530U"),
    ("Intel Core i5 - 10310U (10th Gen) 1.7 Ghz", "Intel Core i5-10310U"),
    ("Intel Core Ultra 7 - 155U 4.8 Ghz", "Intel Core Ultra 7 155U"),
    ("Intel Core i3-4030U 1.9 Ghz Intel HM76 Express", "Intel Core i3-4030U"),
    ("Intel Core i7 (11th Gen)", "Intel Core i7"),
    ("Intel Core i7-10870H Mobile Intel HM470 PCH Chipset", "Intel Core i7-10870H"),
    ("Qualcomm Snapdragon X Elite - X1E-78-100", "Qualcomm Snapdragon X Elite X1E-78-100"),
    ("AMD Ryzen AI 9 HX PRO 375 12c 12 x, 65 W PL2", "AMD Ryzen AI 9 HX PRO 375"),
    (None, None),
])
def test_cpu_name(text, expected):
    assert p.cpu_name(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("NVIDIA Geoforce RTX3050", "NVIDIA GeForce RTX 3050"),
    ("NVIDIA GeForce RTX3050Ti", "NVIDIA GeForce RTX 3050 Ti"),
    ("Nvidia Geforce GTX 1650Ti", "NVIDIA GeForce GTX 1650 Ti"),
    ("NIVIDIA MX 350", "NVIDIA MX350"),
])
def test_gpu_spelling(text, expected):
    assert p.clean_gpu_name(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Intel Core i5-8250U 4c/8t", 8),
    ("Intel Core i7-1165G7 4c/8t", 11),
    ("Intel Core i5-1235U", 12),
    ("Intel Core i7-13700HX (13th Gen)", 13),
    ("Intel Core i7 (11th Gen)", 11),
    ("Intel Core i3-4030U 1.9 Ghz", 4),
    ("Intel Core i5-1035G1 (1st Gen) 1.0 Ghz", 10),
    ("Intel Core Ultra 7 258V", None),
    ("AMD Ryzen 7 5800H", None),
])
def test_intel_generation(text, expected):
    assert p.intel_core_generation(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Intel Core i9-13980HX 24c/32t, 8 x 5.6 GHz", 24),
    ("AMD Hexa Core Ryzen 5 - 7530U", 6),
    ("Intel Atom Quad-Core Z3745", 4),
    ("Intel Core i5-1235U", None),
])
def test_cpu_cores(text, expected):
    assert p.cpu_cores(text) == expected


def test_kaggle_gpu_suffix_is_system_ram_not_vram():
    assert p.split_kaggle_gpu("NVIDIA GeForce RTX 3050 16 GB") == ("NVIDIA GeForce RTX 3050", 16)
    assert p.split_kaggle_gpu("8 GB") == (None, 8)
    assert p.split_kaggle_gpu("Intel Iris Xe") == ("Intel Iris Xe", None)


@pytest.mark.parametrize(("text", "expected"), [
    ("NVIDIA Geforce GTX 1650", "dedicated"),
    ("NVIDIA RTX A500", "dedicated"),
    ("AMD Radeon RX 6500M", "dedicated"),
    ("AMD Radeon R5 M430", "dedicated"),
    ("AMD Radeon 530", "dedicated"),
    ("Intel Arc A350M", "dedicated"),
    ("AMD Radeon 610M", "integrated"),
    ("AMD Radeon 780M", "integrated"),
    ("AMD Radeon RX Vega 10", "integrated"),
    ("AMD Radeon Graphics", "integrated"),
    ("Intel UHD 620", "integrated"),
    ("Intel Arc Graphics 140T", "integrated"),
    ("Intel Arc B390 12-Core", "integrated"),
    ("Qualcomm Adreno GPU", "integrated"),
    ("AMD Radeon RX6500M", "dedicated"),
    ("AMD Radeon Pro WX 3200", "dedicated"),
    ("AMD Radeon HD R7 M265", "dedicated"),
    ("NIVIDIA MX350", "dedicated"),
    ("Intel Iris Xe MAX Graphics", "dedicated"),
    ("AMD Radeon 8060S", "integrated"),
    ("AMD Radeon HD 8670M", None),
    ("AMD Radeon", None),
    ("Intel Arc", None),
    ("AMD Radeon R5", None),
    (None, None),
])
def test_gpu_type(text, expected):
    assert p.gpu_type(text) == expected


def test_gpu_name_and_vram():
    text = "NVIDIA GeForce MX130 - 2048 MB VRAM, Core: 1109 MHz, RAM: 1253 MHz"
    assert p.clean_gpu_name(text) == "NVIDIA GeForce MX130"
    assert p.gpu_vram_gb(text) == 2
    assert p.gpu_vram_gb("Intel Iris Xe 16 GB") is None
    assert p.gpu_vram_gb("Intel Iris Xe Graphics G7 80EUs - 1.024 MB VRAM") == 1
    assert p.gpu_vram_gb("NVIDIA GeForce RTX 4080 - 12 MB VRAM") is None


@pytest.mark.parametrize(("text", "expected"), [
    ("8 GB , DDR4-2400, max. 32 GB", 8),
    ("15.6 GB , LPDDR4", 16),
    ("DDR4-2666, 2666 MT/s MHz, 2 Slots", None),
    ("32 MB , DDR4-3200, Single-Channel, 4 Slots", None),
])
def test_ram(text, expected):
    assert p.ram_gb(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("SSD: 1 TB", (1024, None)),
    ("SSD: 256; HDD: 1 TB, 5400 RPM, SATA", (256, 1024)),
    ("SSD: 512, M.2", (512, None)),
    ("HDD: 1 GB, 7200 RPM", (None, None)),
    ("SSD: 1 GB", (None, None)),
])
def test_kaggle_storage(text, expected):
    assert p.kaggle_storage(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Samsung SSD 970 EVO Plus 1TB , 1024 GB , 876 GB free", 1024),
    ("SK Hynix PC601 NVMe 512 GB, 512 GB", 512),
    ("Netac S930E 1TB", 1024),
    ("Lite-On CA3-8D512", None),
])
def test_nbc_storage(text, expected):
    assert p.nbc_storage_gb(text) == expected


@pytest.mark.parametrize(("text", "expected"), [
    ("Samsung PM981 , 512 GB , 512 GB SSD + 1 TB 7200 RPM HGST HDD, 1406 GB free", True),
    ("Toshiba , 256 GB , Secondary: 1 TB WDC WD10SPZX HDD", True),
    ("Samsung SSD 970 EVO Plus 1TB , 1024 GB , 876 GB free", False),
])
def test_second_drive(text, expected):
    assert p.has_second_drive(text) is expected


def test_display_handles_both_sources():
    kaggle = "15.6 Inches (39.62 cm), 1920 x 1080 Pixels, 141 ppi, LED, FHD 144Hz IPS 300 nits, No"
    nbc = "14.00 inch 16:10, 2880 x 1800 pixel 243 PPI, 10-point touchscreen, OLED, 120 Hz"
    assert p.screen_inches(kaggle) == 15.6
    assert p.resolution(kaggle) == (1920, 1080)
    assert p.refresh_hz(kaggle) == 144
    assert p.panel_type(kaggle) == "IPS"
    assert p.brightness_nits(kaggle) == 300
    assert p.touchscreen(kaggle, "kaggle") is False
    assert p.touchscreen(nbc, "notebookcheck") is True
    assert p.panel_type(nbc) == "OLED"
    assert p.touchscreen("14.00 inch, IPS", "notebookcheck") is None


def test_adapter_power_is_not_battery_capacity():
    assert p.battery_wh("65 W AC Adapter W, 4 Cell, Li-Ion") is None
    assert p.battery_wh("58.7 Wh, 3815 mAh Lithium-Ion") == 58.7
