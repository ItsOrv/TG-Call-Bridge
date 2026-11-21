from tools import e2e_call


def test_call_end_to_end_with_emulated_modem(capsys):
    assert e2e_call.main() == 0
