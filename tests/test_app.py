"""The web demo renders without errors at default and extreme settings."""
import pytest
from streamlit.testing.v1 import AppTest


@pytest.mark.parametrize("noise,threshold", [(1.0, 0.9), (0.0, 0.5), (3.0, 0.999)])
def test_app_renders(noise, threshold):
    at = AppTest.from_file("../app.py", default_timeout=120)
    at.run()
    at.sidebar.slider[0].set_value(100)          # patients: keep the test quick
    at.sidebar.slider[1].set_value(noise)
    at.sidebar.slider[2].set_value(threshold)
    at.run()
    assert not at.exception, at.exception
    assert len(at.tabs) == 5
    assert len(at.metric) == 7  # 4 header + 3 pilot
