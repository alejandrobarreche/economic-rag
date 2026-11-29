"""Comprobación mínima de que el paquete se importa."""

import memoria


def test_version() -> None:
    assert memoria.__version__
