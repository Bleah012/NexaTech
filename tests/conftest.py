"""Shared test data for Program A."""

import pytest


@pytest.fixture
def compatible_skus():
    return {
        "cpu": "CPU-INTEL-12400",
        "motherboard": "MB-MSI-B660M-DDR4",
        "ram": "RAM-KINGSTON-DDR4-16",
        "storage": "SSD-CRUCIAL-MX500-1TB",
        "gpu": "GPU-ASUS-RTX4060",
        "psu": "PSU-CORSAIR-CX650",
    }
