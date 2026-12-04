#!/usr/bin/env python3
"""Create a new script folder under src/ from templates/script.

Usage: python3 tools/new_script.py <domain>/<slug> "<one-line description>"
Example: python3 tools/new_script.py commerce-data/compare-price-audit "Flag variants missing a compare-at price"
"""

import argparse
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
TEMPLATES = REPO / 'templates' / 'script'
KEBAB = re.compile(r'^[a-z0-9]+(-[a-z0-9]+)*$')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('path', help='domain/slug, for example commerce-data/my-check')
    parser.add_argument('description', help='one-line purpose of the script')
    args = parser.parse_args()

    domain, _, slug = args.path.partition('/')
    if not KEBAB.match(domain) or not KEBAB.match(slug):
        parser.error('use lowercase kebab-case, as domain/slug')

    module = slug.replace('-', '_')
    target = REPO / 'src' / domain / slug
    if target.exists():
        parser.error(f'{target.relative_to(REPO)} already exists')

    values = {
        '{{title}}': ' '.join(word.capitalize() for word in slug.split('-')),
        '{{description}}': args.description,
        '{{path}}': f'{domain}/{slug}',
        '{{slug}}': slug,
        '{{module}}': module,
    }
    outputs = {
        'README.md.tmpl': 'README.md',
        'TESTS.md.tmpl': 'TESTS.md',
        'script.py.tmpl': f'{module}.py',
        'test_script.py.tmpl': f'test_{module}.py',
    }

    target.mkdir(parents=True)
    for template, name in outputs.items():
        text = (TEMPLATES / template).read_text(encoding='utf-8')
        for placeholder, value in values.items():
            text = text.replace(placeholder, value)
        (target / name).write_text(text, encoding='utf-8')
    print(f'Created {target.relative_to(REPO)}/')


if __name__ == '__main__':
    raise SystemExit(main())
