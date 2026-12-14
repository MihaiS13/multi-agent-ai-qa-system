"""Tests for the application entry point."""

import pytest

from ai_qa.main import main


def test_main_prints_application_name(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    main()

    # Assert
    captured = capsys.readouterr()

    assert captured.out == "Multi-Agent AI QA System\n"
