"""Check simple Pandoc novel exports against the normalized input document."""
from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from urllib.parse import unquote, urldefrag

XHTML = '{http://www.w3.org/1999/xhtml}'
OPS = '{http://www.idpf.org/2007/ops}'
OPF = '{http://www.idpf.org/2007/opf}'


def inline_text(items: list) -> str:
    parts = []
    for item in items:
        kind = item['t']
        if kind == 'Str':
            parts.append(item['c'])
        elif kind in ('Space', 'SoftBreak', 'LineBreak'):
            parts.append(' ')
        elif kind in ('Emph', 'Strong', 'Strikeout', 'SmallCaps', 'Underline'):
            parts.append(inline_text(item['c']))
        elif kind == 'Quoted':
            quotes = '“”' if item['c'][0]['t'] == 'DoubleQuote' else '‘’'
            parts.append(quotes[0] + inline_text(item['c'][1]) + quotes[1])
        else:
            raise ValueError(f'chapter check does not support inline {kind}')
    return ''.join(parts)


def expected_chapters(blocks: list) -> list:
    chapters = []
    for block in blocks:
        kind = block['t']
        if kind == 'Header' and block['c'][0] == 1:
            title = inline_text(block['c'][2])
            chapters.append([('h1', ' '.join(title.split()))])
        elif not chapters:
            raise ValueError('chapter check requires a leading chapter heading')
        elif kind == 'Para':
            chapters[-1].append(('p', ' '.join(inline_text(block['c']).split())))
        elif kind == 'HorizontalRule':
            chapters[-1].append(('hr', ''))
        else:
            raise ValueError(f'chapter check does not support block {kind}')
    if not chapters:
        raise ValueError('chapter check requires chapters')
    return chapters


def visible(element: ET.Element) -> str:
    # itertext concatenates words at a hard line break.
    for br in element.iter(XHTML + 'br'):
        br.text = ' '
    return ' '.join(''.join(element.itertext()).split())


def verify_chapters(path: Path, blocks: list) -> dict:
    """Read in spine order, never infer order from ZIP names or manifest order."""
    expected = expected_chapters(blocks)
    try:
        with zipfile.ZipFile(path) as book:
            def read(href: str) -> ET.Element:
                return ET.fromstring(book.read('EPUB/' + unquote(href)))

            package = read('content.opf')
            items = {i.attrib['id']: i.attrib['href']
                     for i in package.findall(f'{OPF}manifest/{OPF}item')}
            spine = [items[i.attrib['idref']]
                     for i in package.findall(f'{OPF}spine/{OPF}itemref')]
            if len(spine) != len(expected) + 1 or spine[0] != 'text/title_page.xhtml':
                raise ValueError('chapter check expected title page followed by all chapters')
            nav = read('nav.xhtml')
            links = nav.findall(f'.//{XHTML}nav[@{OPS}type="toc"]//{XHTML}a')
            if len(links) != len(expected):
                raise ValueError('unexpected chapter count in contents')
            for number, (href, link, wanted) in enumerate(zip(spine[1:], links, expected), 1):
                root = read(href)
                target, anchor = urldefrag(link.attrib['href'])
                body = root.find(XHTML + 'body')
                if body is None or len(body) != 1 or body[0].tag != XHTML + 'section':
                    raise ValueError(f'chapter {number} expected one body section')
                section = body[0]
                if (unquote(target) != unquote(href) or not anchor
                        or unquote(anchor) != section.get('id') or visible(link) != wanted[0][1]):
                    raise ValueError(f'chapter {number} contents mismatch')
                actual = [(e.tag.removeprefix(XHTML), visible(e)) for e in section]
                if actual != wanted:
                    first = next((i for i, pair in enumerate(zip(wanted, actual), 1)
                                  if pair[0] != pair[1]), min(len(actual), len(wanted)) + 1)
                    raise ValueError(f'chapter {number} text mismatch at block {first}')
    except (ET.ParseError, KeyError, zipfile.BadZipFile) as exc:
        raise ValueError(f'unreadable chapter package: {exc}') from exc
    return {'chapters': len(expected),
            'paragraphs': sum(tag == 'p' for chapter in expected for tag, _ in chapter),
            'scene_breaks': sum(tag == 'hr' for chapter in expected for tag, _ in chapter)}
