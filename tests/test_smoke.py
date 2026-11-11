from app.main import main


def test_main_runs(capsys):
    main()
    captured = capsys.readouterr()
    assert "Artificial Civilization Engine" in captured.out
