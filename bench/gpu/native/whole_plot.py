"""Render the two nested full-event clocks for the ordinary DD4hep path."""
from pathlib import Path
from html import escape
import csv
import sys


def render(source):
    with source.open() as stream:
        rows = {(row['job'], row['engine']): row for row in csv.DictReader(stream)}
    colors = dict(stock='#4f5f7a', native='#00685c', external='#9c461b')
    labels = dict(stock='Geant4 CPU', native='Native GPU', external='Celeritas')
    groups = [('512 events', [(63117944, 'stock'), (63117887, 'native'), (63117887, 'external'),
                              (63118063, 'external'), (63118063, 'native')]),
              ('512 events, regional offload', [(63119977, 'external'), (63119977, 'native'),
                                            (63120763, 'native'), (63120763, 'external')]),
              ('1,024 events', [(63118164, 'stock'), (63118673, 'native'), (63118673, 'external')])]
    if ('63123874','native') in rows:
        assert all(rows['63123874',engine]['audit']=='63123876' for engine in ('native','external'))
        groups.append(('5,120 events, regional offload', [(63123874,'native'),(63123874,'external')]))
    height = 170 + sum(46 + 40*len(members) for label,members in groups)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 {height}" role="img">',
           '<title>Node milliseconds per golden event from HepMC to output</title>',
           '<desc>Colored bars give event loop time. The gray extension is the rest of launch through exit. The same event count is used for both clocks.</desc>',
           f'<rect width="1060" height="{height}" fill="#f8fafc"/><g font-family="system-ui,sans-serif">']
    def text(x, y, value, size=15, weight=400, color='#183448', anchor='start'):
        out.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" '
                   f'text-anchor="{anchor}">{escape(str(value))}</text>')
    def box(x, y, width, height, color):
        out.append(f'<rect x="{x}" y="{y}" width="{width:.2f}" height="{height}" fill="{color}"/>')
    text(24, 36, 'Full detector simulation and output', 25, 700)
    text(24, 63, 'Node ms per golden event. A shorter bar is faster.', 16)
    box(624, 48, 24, 16, colors['native'])
    text(658, 62, 'Event loop')
    box(790, 48, 24, 16, '#c6d1db')
    text(824, 62, 'Remaining process time')
    for tick in range(0, 251, 50):
        x = 265+tick*2.37
        box(x, 106, 1, height-172, '#d8e1e8')
        text(x, 97, tick, 13, color='#475d70', anchor='middle')
    text(937, 97, 'Loop', 14, 650, anchor='end')
    text(1034, 97, 'Total', 14, 650, anchor='end')
    y = 128
    for label, members in groups:
        text(24, y, label, 17, 700)
        for job, engine in members:
            row = rows[str(job), engine]
            assert int(row['events']) == int(label.split()[0].replace(',', ''))
            a, b = float(row['loop_ms']), float(row['outer_ms'])
            assert 0 < a <= b < 250
            y += 40
            text(24, y, labels[engine], 16, 650, colors[engine])
            text(151, y, job, 14, color='#475d70')
            box(265, y-17, b*2.37, 22, '#c6d1db')
            box(265, y-17, a*2.37, 22, colors[engine])
            text(937, y, f'{a:.2f}', 16, 600, colors[engine], 'end')
            text(1034, y, f'{b:.2f}', 16, 650, anchor='end')
        y += 46
    text(24, height-34, 'Rows identify Slurm jobs. Each GPU pair used the same four A100s and 64 CPU cores. CPU nodes had 128 cores.', 15)
    text(24, height-12, 'Totals include process startup and exit. Physics coverage and recorded truth differ between engines.', 15)
    return '\n'.join(out + ['</g></svg>', ''])


if __name__ == '__main__':
    Path(sys.argv[2]).write_text(render(Path(sys.argv[1])))
