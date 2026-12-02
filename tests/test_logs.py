import logging

import pytest

from smart_trainer.logs import APP_LOGGER, log_path, setup_logging


@pytest.fixture
def library_configured_logging():
    """The root logger as a library leaves it (fit_tool calls basicConfig on import).

    The root logger's handlers and level are restored afterwards, pytest's own included.
    """
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    root.handlers = []
    logging.basicConfig(format="%(message)s")  # what fit_tool/utils/logging.py does
    yield
    for handler in root.handlers:
        handler.close()
    root.handlers, root.level = handlers, level
    logging.getLogger(APP_LOGGER).setLevel(logging.NOTSET)


@pytest.mark.usefixtures("library_configured_logging")
def test_console_logging_shows_info_messages(capsys):
    assert setup_logging(to_file=False) is None
    logging.getLogger("smart_trainer.ble").info("Zwift Click: connected")
    assert "INFO smart_trainer.ble: Zwift Click: connected" in capsys.readouterr().err


@pytest.mark.usefixtures("library_configured_logging")
def test_file_logging_writes_info_messages():
    path = setup_logging(to_file=True)
    logging.getLogger("smart_trainer.ble").info("Zwift Click: connected")
    for handler in logging.getLogger().handlers:
        handler.flush()
    assert path == log_path()
    text = log_path().read_text(encoding="utf-8")
    assert "INFO smart_trainer.ble: Zwift Click: connected" in text


@pytest.mark.usefixtures("library_configured_logging")
@pytest.mark.parametrize("debug", [False, True])
@pytest.mark.parametrize("to_file", [False, True])
def test_debug_adds_the_apps_own_details_only(capsys, to_file, debug):
    setup_logging(to_file=to_file, debug=debug)
    logging.getLogger("smart_trainer.ble.ftms").debug("write op 0x04")
    logging.getLogger("bleak.backends").debug("library detail")
    logging.getLogger("bleak.backends").info("library info")
    for handler in logging.getLogger().handlers:
        handler.flush()
    text = log_path().read_text(encoding="utf-8") if to_file else capsys.readouterr().err
    assert ("DEBUG smart_trainer.ble.ftms: write op 0x04" in text) == debug
    assert "library info" in text and "library detail" not in text


@pytest.mark.usefixtures("library_configured_logging")
def test_setting_up_again_without_debug_turns_it_off(capsys):
    setup_logging(to_file=False, debug=True)
    setup_logging(to_file=False)
    logging.getLogger("smart_trainer.ble.ftms").debug("write op 0x04")
    assert "write op" not in capsys.readouterr().err
