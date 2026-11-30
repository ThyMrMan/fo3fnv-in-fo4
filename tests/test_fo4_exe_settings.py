"""Text game settings read from the game executable's defaults.

See: docs/fork/fo4_pipeline.md#reputation-messages
"""

from fo4_import.base.exe_settings import default_text


def test_default_is_the_text_after_the_settings_padded_name(tmp_path):
    """The name must match whole; the default is the next text after its padding."""
    exe = tmp_path / 'FalloutNV.exe'
    exe.write_bytes(b'MZ\0sRepDescIcon\0\0icon\0sRepDesc\0\0\0People like you.\0\0other\0')
    assert default_text('sRepDesc', exe) == 'People like you.'
    assert default_text('sRepDescIcon', exe) == 'icon'
    assert default_text('sMissing', exe) == ''
    assert default_text('sRepDesc', tmp_path / 'none.exe') == ''
