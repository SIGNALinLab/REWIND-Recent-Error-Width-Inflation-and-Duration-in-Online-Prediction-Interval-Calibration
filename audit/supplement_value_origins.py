"""Attach unrounded sources to the two sets of generated supplement tables."""
import csv


def tagged_value(rows, first_id, identifier, raw, source, calculation, display):
    value_id = first_id + len(rows)
    color = 0x408000 + value_id
    rgb = ' '.join(str(((color >> bits) & 255) / 255) for bits in (16, 8, 0))
    rows.append(dict(id=value_id, identifier=identifier, raw=raw, source=source,
                     calculation=calculation, typeset=display, rgb=color))
    return r'\EvidencePiece{' + rgb + '}{' + display + '}'


def write_origins(destination, rows):
    if len({r['id'] for r in rows}) != len(rows) or len({r['identifier'] for r in rows}) != len(rows):
        raise ValueError('Supplement values must have distinct identifiers.')
    with destination.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
