"""Simulated hardware, prices, stock, and firmware support for US-02."""

# Power draw is a demonstration estimate in watts. Prices are in KES minor units.
DEMO_CATALOG = (
    # Processors
    dict(
        sku="CPU-INTEL-12400", category="cpu", name="Intel Core i5-12400",
        price_minor=2_050_000, quantity_on_hand=9,
        socket="LGA1700", processor_family="intel-core-12th", power_draw_w=117,
    ),
    dict(
        sku="CPU-INTEL-14600K", category="cpu", name="Intel Core i5-14600K",
        price_minor=4_050_000, quantity_on_hand=4,
        socket="LGA1700", processor_family="intel-core-14th", power_draw_w=181,
    ),
    dict(
        sku="CPU-AMD-5600", category="cpu", name="AMD Ryzen 5 5600",
        price_minor=1_650_000, quantity_on_hand=7,
        socket="AM4", processor_family="amd-ryzen-5000", power_draw_w=88,
    ),
    dict(
        sku="CPU-AMD-7600", category="cpu", name="AMD Ryzen 5 7600",
        price_minor=2_850_000, quantity_on_hand=6,
        socket="AM5", processor_family="amd-ryzen-7000", power_draw_w=88,
    ),
    dict(
        sku="CPU-AMD-9700X", category="cpu", name="AMD Ryzen 7 9700X",
        price_minor=5_350_000, quantity_on_hand=0,
        socket="AM5", processor_family="amd-ryzen-9000", power_draw_w=88,
    ),
    # Motherboards
    dict(
        sku="MB-MSI-B660M-DDR4", category="motherboard", name="MSI PRO B660M-A DDR4",
        price_minor=1_950_000, quantity_on_hand=5,
        socket="LGA1700", supported_processor_families=["intel-core-12th"],
        memory_type="DDR4", max_memory_capacity_gb=128,
        supported_storage_interfaces=["m2_nvme", "m2_sata", "sata"], power_draw_w=45,
    ),
    dict(
        sku="MB-GIGABYTE-B760M", category="motherboard", name="Gigabyte B760M DS3H DDR5",
        price_minor=2_450_000, quantity_on_hand=4,
        socket="LGA1700", supported_processor_families=["intel-core-12th", "intel-core-14th"],
        memory_type="DDR5", max_memory_capacity_gb=128,
        supported_storage_interfaces=["m2_nvme", "sata"], power_draw_w=45,
    ),
    dict(
        sku="MB-MSI-B550M", category="motherboard", name="MSI B550M PRO-VDH WIFI",
        price_minor=1_680_000, quantity_on_hand=0,
        socket="AM4", supported_processor_families=["amd-ryzen-5000"],
        memory_type="DDR4", max_memory_capacity_gb=128,
        supported_storage_interfaces=["m2_nvme", "sata"], power_draw_w=45,
    ),
    dict(
        sku="MB-ASUS-B650", category="motherboard", name="ASUS TUF GAMING B650-PLUS WIFI",
        price_minor=3_420_000, quantity_on_hand=3,
        socket="AM5", supported_processor_families=["amd-ryzen-7000", "amd-ryzen-9000"],
        memory_type="DDR5", max_memory_capacity_gb=192,
        supported_storage_interfaces=["m2_nvme", "sata"], power_draw_w=50,
    ),
    dict(
        sku="MB-ASROCK-A620M", category="motherboard", name="ASRock A620M-HDV/M.2",
        price_minor=1_730_000, quantity_on_hand=5,
        socket="AM5", supported_processor_families=["amd-ryzen-7000"],
        memory_type="DDR5", max_memory_capacity_gb=96,
        supported_storage_interfaces=["m2_nvme", "sata"], power_draw_w=40,
    ),
    # Memory kits
    dict(
        sku="RAM-CRUCIAL-DDR4-8", category="ram", name="Crucial DDR4-3200 8 GB",
        price_minor=310_000, quantity_on_hand=11,
        memory_type="DDR4", memory_capacity_gb=8, power_draw_w=3,
    ),
    dict(
        sku="RAM-KINGSTON-DDR4-16", category="ram", name="Kingston FURY Beast DDR4-3200 16 GB",
        price_minor=630_000, quantity_on_hand=8,
        memory_type="DDR4", memory_capacity_gb=16, power_draw_w=5,
    ),
    dict(
        sku="RAM-KINGSTON-DDR5-32", category="ram", name="Kingston FURY Beast DDR5-5600 32 GB",
        price_minor=1_380_000, quantity_on_hand=6,
        memory_type="DDR5", memory_capacity_gb=32, power_draw_w=8,
    ),
    dict(
        sku="RAM-GSKILL-DDR5-64", category="ram", name="G.Skill Ripjaws S5 DDR5-5600 64 GB",
        price_minor=2_680_000, quantity_on_hand=0,
        memory_type="DDR5", memory_capacity_gb=64, power_draw_w=10,
    ),
    dict(
        sku="RAM-CORSAIR-DDR5-128", category="ram", name="Corsair Vengeance DDR5-5600 128 GB",
        price_minor=4_950_000, quantity_on_hand=2,
        memory_type="DDR5", memory_capacity_gb=128, power_draw_w=16,
    ),
    # Storage
    dict(
        sku="SSD-SAMSUNG-990EVO-1TB", category="storage", name="Samsung 990 EVO NVMe 1 TB",
        price_minor=1_230_000, quantity_on_hand=8,
        storage_interface="m2_nvme", storage_capacity_gb=1000, power_draw_w=7,
    ),
    dict(
        sku="SSD-WD-SN770-2TB", category="storage", name="WD Black SN770 NVMe 2 TB",
        price_minor=2_050_000, quantity_on_hand=5,
        storage_interface="m2_nvme", storage_capacity_gb=2000, power_draw_w=8,
    ),
    dict(
        sku="SSD-CRUCIAL-MX500-1TB", category="storage", name="Crucial MX500 SATA 1 TB",
        price_minor=985_000, quantity_on_hand=7,
        storage_interface="sata", storage_capacity_gb=1000, power_draw_w=5,
    ),
    dict(
        sku="SSD-KINGSTON-A400-480GB", category="storage", name="Kingston A400 SATA 480 GB",
        price_minor=495_000, quantity_on_hand=0,
        storage_interface="sata", storage_capacity_gb=480, power_draw_w=4,
    ),
    dict(
        sku="SSD-TRANSCEND-430S-512GB", category="storage", name="Transcend 430S M.2 SATA 512 GB",
        price_minor=670_000, quantity_on_hand=3,
        storage_interface="m2_sata", storage_capacity_gb=512, power_draw_w=4,
    ),
    # Graphics cards
    dict(
        sku="GPU-MSI-GTX1650", category="gpu", name="MSI GeForce GTX 1650 VENTUS XS 4 GB",
        price_minor=1_950_000, quantity_on_hand=4, power_draw_w=75,
    ),
    dict(
        sku="GPU-ASUS-RTX4060", category="gpu", name="ASUS Dual GeForce RTX 4060 8 GB",
        price_minor=4_650_000, quantity_on_hand=7, power_draw_w=115,
    ),
    dict(
        sku="GPU-SAPPHIRE-RX7600", category="gpu", name="Sapphire PULSE Radeon RX 7600 8 GB",
        price_minor=3_950_000, quantity_on_hand=5, power_draw_w=165,
    ),
    dict(
        sku="GPU-SAPPHIRE-RX7800XT", category="gpu", name="Sapphire PULSE Radeon RX 7800 XT 16 GB",
        price_minor=7_580_000, quantity_on_hand=0, power_draw_w=263,
    ),
    dict(
        sku="GPU-GIGABYTE-RTX4080S", category="gpu", name="Gigabyte GeForce RTX 4080 SUPER 16 GB",
        price_minor=16_950_000, quantity_on_hand=2, power_draw_w=320,
    ),
    # Power supplies
    dict(
        sku="PSU-CORSAIR-CV450", category="psu", name="Corsair CV450 450 W",
        price_minor=660_000, quantity_on_hand=8, power_capacity_w=450,
    ),
    dict(
        sku="PSU-MSI-A550BN", category="psu", name="MSI MAG A550BN 550 W",
        price_minor=820_000, quantity_on_hand=7, power_capacity_w=550,
    ),
    dict(
        sku="PSU-CORSAIR-CX650", category="psu", name="Corsair CX650 650 W",
        price_minor=1_080_000, quantity_on_hand=6, power_capacity_w=650,
    ),
    dict(
        sku="PSU-SEASONIC-GX750", category="psu", name="Seasonic FOCUS GX-750 750 W",
        price_minor=1_850_000, quantity_on_hand=0, power_capacity_w=750,
    ),
    dict(
        sku="PSU-CORSAIR-RM850E", category="psu", name="Corsair RM850e 850 W",
        price_minor=2_130_000, quantity_on_hand=4, power_capacity_w=850,
    ),
)
