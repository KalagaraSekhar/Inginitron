import pytest
from app.sandbox import SandboxConfig

@pytest.mark.parametrize("value", ["0", "0.0", "0.00"])
def test_zero_cpu_limit_is_rejected(value):
    with pytest.raises(ValueError):
        SandboxConfig(cpu_limit=value)

@pytest.mark.parametrize("value", ["0.1", "1", "1.5", ".25"])
def test_positive_cpu_limit_is_accepted(value):
    SandboxConfig(cpu_limit=value)
