import textwrap


PAGE_WIDTH = 612
PAGE_HEIGHT = 792
LEFT_MARGIN = 48
TOP_POSITION = 746
BOTTOM_MARGIN = 48


def _pdf_text(value):
    normalized = ' '.join(str(value).split())
    encoded = normalized.encode('cp1252', errors='replace')
    escaped = bytearray(b'(')
    for character in encoded:
        if character in (ord('('), ord(')'), ord('\\')):
            escaped.append(ord('\\'))
        escaped.append(character)
    escaped.append(ord(')'))
    return bytes(escaped)


def _page_content(lines, page_number, page_count):
    commands = []
    y_position = TOP_POSITION
    for text, font_size, bold in lines:
        if not text:
            y_position -= 7
            continue
        width = max(28, int((PAGE_WIDTH - LEFT_MARGIN * 2) / (font_size * 0.53)))
        wrapped = textwrap.wrap(
            str(text),
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
        ) or ['']
        for part in wrapped:
            commands.append(
                b'BT /F' + (b'2' if bold else b'1')
                + f' {font_size} Tf {LEFT_MARGIN} {y_position} Td '.encode('ascii')
                + _pdf_text(part)
                + b' Tj ET\n'
            )
            y_position -= font_size + 5

    commands.append(
        f'BT /F1 8 Tf {LEFT_MARGIN} 24 Td '.encode('ascii')
        + _pdf_text(f'Clickwise Admin Report | Page {page_number} of {page_count}')
        + b' Tj ET\n'
    )
    return b''.join(commands)


def render_pdf(lines):
    pages = []
    current_page = []
    y_position = TOP_POSITION
    for text, font_size, bold in lines:
        if not text:
            current_page.append((text, font_size, bold))
            y_position -= 7
            continue
        width = max(28, int((PAGE_WIDTH - LEFT_MARGIN * 2) / (font_size * 0.53)))
        wrapped = textwrap.wrap(
            str(text),
            width=width,
            break_long_words=True,
            break_on_hyphens=False,
        ) or ['']
        for part in wrapped:
            if y_position - font_size < BOTTOM_MARGIN:
                pages.append(current_page)
                current_page = []
                y_position = TOP_POSITION
            current_page.append((part, font_size, bold))
            y_position -= font_size + 5
    if current_page or not pages:
        pages.append(current_page)

    objects = {
        1: b'<< /Type /Catalog /Pages 2 0 R >>',
        3: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica '
           b'/Encoding /WinAnsiEncoding >>',
        4: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold '
           b'/Encoding /WinAnsiEncoding >>',
    }
    page_ids = []
    for index, page_lines in enumerate(pages, start=1):
        page_id = 5 + (index - 1) * 2
        content_id = page_id + 1
        page_ids.append(page_id)
        content = _page_content(page_lines, index, len(pages))
        objects[page_id] = (
            f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] '
            f'/Resources << /ProcSet [/PDF /Text] '
            f'/Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>'
        ).encode('ascii')
        objects[content_id] = (
            f'<< /Length {len(content)} >>\nstream\n'.encode('ascii')
            + content
            + b'endstream'
        )
    objects[2] = (
        f'<< /Type /Pages /Kids [{" ".join(f"{page_id} 0 R" for page_id in page_ids)}] '
        f'/Count {len(page_ids)} >>'
    ).encode('ascii')

    output = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0] * (max(objects) + 1)
    for object_id in range(1, max(objects) + 1):
        offsets[object_id] = len(output)
        output.extend(f'{object_id} 0 obj\n'.encode('ascii'))
        output.extend(objects[object_id])
        output.extend(b'\nendobj\n')

    xref_position = len(output)
    output.extend(f'xref\n0 {len(offsets)}\n'.encode('ascii'))
    output.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        output.extend(f'{offset:010} 00000 n \n'.encode('ascii'))
    output.extend(
        f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n'
        f'startxref\n{xref_position}\n%%EOF\n'.encode('ascii')
    )
    return bytes(output)
