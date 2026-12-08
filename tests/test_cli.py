import os

import pytest

from codemusic.cli import main


@pytest.mark.parametrize("collision", ["default-wav", "wav", "midi", "outputs", "hardlink"])
def test_export_rejects_overlapping_paths_before_writing(tmp_path, capsys, collision):
    source = tmp_path / ("input.wav" if collision == "default-wav" else "input.py")
    source.write_bytes(b"print(1)")
    output = tmp_path / "output.wav"
    args = [str(source)]
    if collision == "hardlink":
        os.link(source, output)
        args += ["-o", str(output)]
    elif collision == "wav":
        args += ["-o", str(source)]
    elif collision == "midi":
        args += ["-o", str(output), "--midi", str(source)]
    elif collision == "outputs":
        args += ["-o", str(output), "--midi", str(output)]
    assert main(args) == 1
    assert "distinct files" in capsys.readouterr().err
    assert source.read_bytes() == b"print(1)"
    assert not output.exists() or output.samefile(source)
