"""Minimal allow-list sanitizer for simulated email markup."""

from html import escape
from html.parser import HTMLParser


ALLOWED_TAGS = {
    'p', 'br', 'strong', 'em', 'b', 'i', 'u', 'ul', 'ol', 'li', 'blockquote',
    'div', 'span', 'h2', 'h3', 'hr', 'pre', 'code', 'table', 'thead', 'tbody',
    'tr', 'td', 'th',
}
VOID_TAGS = {'br', 'hr'}
BLOCKED_CONTENT_TAGS = {'script', 'style', 'iframe', 'object', 'embed', 'svg', 'math', 'form', 'template'}


class _EmailHTMLSanitizer(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.blocked_depth = 0
        self.blocked_tags = []

    def handle_starttag(self, tag, _attrs):
        if self.blocked_depth:
            if tag in BLOCKED_CONTENT_TAGS:
                self.blocked_depth += 1
                self.blocked_tags.append(tag)
            return
        if tag in BLOCKED_CONTENT_TAGS:
            self.blocked_depth = 1
            self.blocked_tags.append(tag)
            return
        safe_tag = 'span' if tag == 'a' else tag
        if safe_tag in ALLOWED_TAGS:
            self.parts.append(f'<{safe_tag}>')

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID_TAGS:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.blocked_depth:
            if self.blocked_tags and tag == self.blocked_tags[-1]:
                self.blocked_tags.pop()
                self.blocked_depth -= 1
            return
        safe_tag = 'span' if tag == 'a' else tag
        if safe_tag in ALLOWED_TAGS and safe_tag not in VOID_TAGS:
            self.parts.append(f'</{safe_tag}>')

    def handle_data(self, data):
        if not self.blocked_depth:
            self.parts.append(escape(data, quote=False))

    def handle_entityref(self, name):
        if not self.blocked_depth:
            self.parts.append(f'&amp;{escape(name)};')

    def handle_charref(self, name):
        if not self.blocked_depth:
            self.parts.append(f'&amp;#{escape(name)};')


def sanitize_email_html(value):
    parser = _EmailHTMLSanitizer()
    parser.feed(value or '')
    parser.close()
    return ''.join(parser.parts)
