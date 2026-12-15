from pathlib import Path

from streamlit.testing.v1 import AppTest

from src import config


def test_streamlit(monkeypatch):
    monkeypatch.setattr(config, "KEY", "")
    app = AppTest.from_file(str(Path(__file__).parents[1] / "src/app.py"), default_timeout=45).run()
    assert not app.exception
    app.chat_input[0].set_value("Do I have anemia?").run()
    assert app.session_state["history"][0][1].kind == "safety_refusal"
    app.selectbox[0].select("LIP-03").run()
    assert not app.session_state["history"]
    app.chat_input[0].set_value("Explain non-HDL cholesterol").run()
    assert "Unclassified" in app.session_state["history"][0][1].text
    assert not app.exception
