"""Checked substitutions for browser pages shared by Studio and the demo."""


def replace_required(text, *changes):
    for change in changes:
        if change[0] not in text:
            raise ValueError("Page template missing marker: {!r}".format(change[0]))
        text = text.replace(*change)
    return text
