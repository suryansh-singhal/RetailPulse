"""Smoke test for dashboards/streamlit_app.py.

Streamlit and Plotly are replaced by light stubs, so this test checks that the app's own
logic (data loading, filters, KPI maths, RFM, forecast, tab code) runs end to end without
errors on real data. It does NOT verify visual rendering - run the app to check that.
"""
import runpy
import sys
import types

import pytest

from src.config import PROJECT_ROOT


class Stub:
    """Absorbs any call/attribute; usable as a context manager."""
    def __init__(self, *a, **k):
        pass

    def __call__(self, *a, **k):
        return Stub()

    def __getattr__(self, name):
        return Stub()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeStreamlit(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.sidebar = _Sidebar()
        self.calls: list[str] = []

    def cache_data(self, *a, **k):
        return a[0] if a and callable(a[0]) else (lambda f: f)

    def columns(self, spec, *a, **k):
        return [Stub() for _ in range(spec if isinstance(spec, int) else len(spec))]

    def tabs(self, labels):
        return [Stub() for _ in labels]

    def multiselect(self, label, options, default=None, **k):
        return default if default is not None else []

    def selectbox(self, label, options, **k):
        return list(options)[0]

    def text_input(self, *a, **k):
        return ""

    def date_input(self, label, value=None, **k):
        return value

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Stub()


class _Sidebar(Stub):
    def date_input(self, label, value=None, **k):
        return value

    def multiselect(self, label, options, default=None, **k):
        return default if default is not None else []


@pytest.fixture
def fake_modules(monkeypatch, small_sales_flat):
    fake_plotly = types.ModuleType("plotly")
    px, go = types.ModuleType("plotly.express"), types.ModuleType("plotly.graph_objects")
    px.__getattr__ = lambda name: Stub()
    go.Figure = Stub
    fake_plotly.express, fake_plotly.graph_objects = px, go
    for name, mod in {"streamlit": FakeStreamlit(), "plotly": fake_plotly, "plotly.express": px,
                      "plotly.graph_objects": go}.items():
        monkeypatch.setitem(sys.modules, name, mod)
    monkeypatch.setattr("src.analytics.data_access.load_sales_flat", lambda source="auto": small_sales_flat)
    return sys.modules["streamlit"]


def test_streamlit_app_runs_on_data(fake_modules):
    runpy.run_path(str(PROJECT_ROOT / "dashboards" / "streamlit_app.py"), run_name="__main__")
