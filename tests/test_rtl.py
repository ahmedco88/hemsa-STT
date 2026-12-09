"""Right-to-left display: direction from the FIRST strong letter, the RTL face for
ANY Arabic letter, and marks only around text that starts right-to-left."""

from hemsa.ui import theme


def test_direction_follows_the_first_strong_letter():
    assert theme.is_rtl("مرحبا hello")
    assert theme.is_rtl("  123 مرحبا")          # digits and spaces are not strong
    assert not theme.is_rtl("Patient says صداع")
    assert not theme.is_rtl("")


def test_any_arabic_letter_switches_the_face_but_not_the_direction():
    mixed = "Patient says صداع"
    assert theme.font_for(mixed, ("Figtree", 11)) == (theme.RTL_FACE, 12)
    assert theme.bidi(mixed) == mixed
    assert theme.font_for("plain", ("Figtree", 11)) == ("Figtree", 11)
    assert theme.font_for("صداع", (theme.RTL_FACE, 11)) == (theme.RTL_FACE, 11)


def test_marks_wrap_rtl_text_only():
    assert theme.bidi("مرحبا.") == f"{theme.RLE}مرحبا.{theme.PDF}"
    assert theme.bidi("hello.") == "hello."
