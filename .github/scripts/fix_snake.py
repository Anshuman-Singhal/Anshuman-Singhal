import re, glob, sys

DURATION_MS = '12000ms'

pat = re.compile(r'@keyframes (c[0-9a-z]+)\{([\d.]+)%\{fill:var\(--(c\d)\)\}([\d.]+)%,100%\{fill:var\(--ce\)\}\}')

def repl(m):
    name, a, lvl, b = m.group(1), m.group(2), m.group(3), m.group(4)
    return (f'@keyframes {name}{{{a}%{{fill:var(--{lvl})}}{b}%,93%{{fill:var(--ce)}}'
            f'96%,100%{{fill:var(--{lvl})}}}}')

for path in glob.glob('dist/*.svg'):
    svg = open(path).read()
    svg = re.sub(r'\d+ms', DURATION_MS, svg)
    svg = pat.sub(repl, svg)
    open(path, 'w').write(svg)
    print('patched', path)
