import signal
import sys

import pytest
from helpers import interrupt_a_real_qcw_run

from qchem_workbench.cli import main as cli_main


def test_sigterm_stops_a_run_as_an_interrupt_and_the_previous_handler_comes_back():
    before = signal.getsignal(signal.SIGTERM)
    with cli_main._signals_as_interrupt():
        handler = signal.getsignal(signal.SIGTERM)
        with pytest.raises(KeyboardInterrupt):
            handler(signal.SIGTERM, None)
    assert signal.getsignal(signal.SIGTERM) == before


@pytest.mark.skipif(sys.platform != "win32", reason="SIGBREAK exists only on Windows")
def test_ctrl_break_stops_a_run_as_an_interrupt_and_the_previous_handler_comes_back():
    before = signal.getsignal(signal.SIGBREAK)
    with cli_main._signals_as_interrupt():
        handler = signal.getsignal(signal.SIGBREAK)
        assert handler != before
        with pytest.raises(KeyboardInterrupt):
            handler(signal.SIGBREAK, None)
    assert signal.getsignal(signal.SIGBREAK) == before


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM is the stop signal off Windows")
def test_a_real_qcw_run_sent_sigterm_cancels_its_job_and_exits_130(tmp_path):
    code, states = interrupt_a_real_qcw_run(tmp_path, lambda child: child.send_signal(
        signal.SIGTERM))
    assert code == 130 and states == ["cancelled"]
