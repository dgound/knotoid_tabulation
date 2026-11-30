"""Audit theta geometry, preserved reductions, and grouped successful cases."""
from pathlib import Path
import re
import json
from source_geometry import convert, presentation, cyclic

ROOT = Path(__file__).resolve().parent
raw_tex = (ROOT / 'proofs_calculations.tex').read_text()
main_excerpt = (ROOT / 'main_theorem.tex').read_text()
archive = (ROOT / 'verification' / 'full_presentations.tex').read_text()
DATA = {
    7: ([-1,-2,3,4,-3,2,-5,1,5,-4], '---++', [7,3], 'pf:d7-calculations'),
    19: ([-1,2,-3,4,-5,1,-2,3,5,-4], '---++', [8], 'pf:d19-calculations'),
    21: ([-1,2,-3,4,-5,1,5,-2,-4,3], '-+--+', [6,8], 'pf:s6-calculations'),
    24: ([-1,2,-3,4,5,-4,-2,1,3,-5], '----+', [2,4], 'pf:s5-calculations'),
}
X = r'x_\{?(\d+)\}?'
CROSSING = re.compile(X + r'\s*&=C\(' + X + r'(\^\{-1\})?,' + X + r'\)')
VAR = r'x_\{?(\d+)\}?(?:\^\{(-1)\})?'
VERTEX = re.compile(VAR + r'\s*' + VAR + r'\s*' + VAR + r'\s*&?=\s*1')
ALIGN = re.compile(r'\\begin\{align\*\}(.*?)\\end\{align\*\}', re.S)
MATH_TOKEN = re.compile(
    r'\\begin\{(align\*|equation\*?)\}.*?\\end\{\1\}'
    r'|\\\[.*?\\\]'
    r'|\$(?:\\.|[^$])*?\$', re.S
)
CASE_MARK = re.compile(r'% BEGIN CASE (D(?:7|19|21|24))\s*(.*?)% END CASE \1', re.S)
new = json.loads((ROOT / 'audit_new_pairs.json').read_text())
PAIR_LABELS = {
    7: ('(5_7,5_{421})', 'D_7'),
    19: ('(5_{19},5_{796})', 'D_{19}'),
    21: ('(5_{21},5_{814})', 'D_{21}'),
    24: ('(5_{24},5_{891})', 'D_{24}'),
}
HISTORICAL_VISIBLE = re.compile(r'(?<![A-Za-z0-9])D_\{?(?:i|7|19|21|24)\}?(?![A-Za-z0-9])')


def visible_source(text):
    return '\n'.join(line.split('%', 1)[0] for line in text.splitlines())


def normalize_pair_labels(text):
    for label, (pair, historical) in PAIR_LABELS.items():
        count = text.count(pair)
        assert count > 0, (label, 'visible pair label missing')
        text = text.replace(pair, historical)
    return text


# Validate public labels before normalizing them for the historical archive parser.
for source_name, source_text in (('appendix', raw_tex), ('main theorem excerpt', main_excerpt)):
    visible = visible_source(source_text)
    assert not HISTORICAL_VISIBLE.search(visible), (source_name, 'visible D_i notation remains')
for m in CASE_MARK.finditer(raw_tex):
    expected_pair = PAIR_LABELS[int(m.group(1)[1:])][0]
    heading = m.group(2).strip().split('\n\n', 1)[0]
    assert expected_pair in heading, (m.group(1), 'case heading does not name its pair', heading)
assert all(pair in visible_source(main_excerpt) for pair, _ in PAIR_LABELS.values()), 'main theorem excerpt pair list incomplete'
tex = normalize_pair_labels(raw_tex)


def math_tokens(section):
    return [re.sub(r'\s+', ' ', m.group(0).strip()) for m in MATH_TOKEN.finditer(section)]


def case_section(source, ref):
    start = source.split('\\label{' + ref + '}', 1)[1]
    stops = [p for p in (start.find('\\subsection{'), start.find('\\begin{remark}')) if p >= 0]
    return start[:min(stops)] if stops else start


def current_case(label):
    key = f'D{label}'
    hits = [m.group(2) for m in CASE_MARK.finditer(tex) if m.group(1) == key]
    assert len(hits) == 1, (label, 'current case markers', len(hits))
    body = hits[0].lstrip('\n')
    heading, separator, remainder = body.partition('\n\n')
    assert separator and heading.startswith(r'\medskip\noindent\textit{The pair')
    assert f'$D_{label}$' in heading or f'$D_{{{label}}}$' in heading, (label, heading)
    return remainder


def group_section(group):
    anchor = r'\subsection{The $S_' + str(group) + r'$ calculations}'
    start = tex.index(anchor)
    tail = tex[start:]
    stop = tail.find(r'\subsection{', len(anchor))
    remark = tail.find(r'\begin{remark}', len(anchor))
    stops = [p for p in (stop, remark) if p >= 0]
    return tail[:min(stops)] if stops else tail

def group_header(group):
    section = group_section(group)
    marker = section.find('% BEGIN CASE')
    assert marker >= 0, (group, 'missing case marker')
    return section[:marker]


def full_blocks(section, crossing_count):
    return [m for m in ALIGN.finditer(section)
            if len(CROSSING.findall(m.group(1))) == crossing_count]


def crossings_in_block(block):
    printed = []
    for out, conj, inv, inc in CROSSING.findall(block):
        c = int(conj) * (-1 if inv else 1)
        printed.append(cyclic([c, int(inc), -c, -int(out)]))
    return printed


def vertex_word(match, offset):
    n = int(match.group(offset))
    return -n if match.group(offset + 1) else n


def vertex_relators(section):
    return [[vertex_word(m, 1), vertex_word(m, 3), vertex_word(m, 5)]
            for m in VERTEX.finditer(section)]


def full_table(section, label):
    """Find the one archived exhaustive yes/no table and return its rows."""
    displays = [m for m in MATH_TOKEN.finditer(section) if m.group(0).startswith(r'\[')]
    candidates = []
    if label in (7, 21):
        row_re = re.compile(r'(?m)^(\d{6})&\\text\{(yes|no)\}&\\text\{(yes|no)\}')
    else:
        row_re = re.compile(
            r'(?m)^\((\d),(\d)\)&(\d{5})&\\text\{(yes|no)\}&\\text\{(yes|no)\}'
        )
    for display in displays:
        rows = row_re.findall(display.group(0))
        if rows:
            candidates.append((display, rows))
    expected = 12 if label in (7, 21) else 15
    assert len(candidates) == 1 and len(candidates[0][1]) == expected, (
        label, 'archived exhaustive yes/no table', [len(x[1]) for x in candidates]
    )
    return candidates[0]


def successful_set(label, rows):
    result = set()
    if label in (7, 21):
        for u, original, reversed_ in rows:
            if original == 'yes': result.add(('original', u))
            if reversed_ == 'yes': result.add(('reverse', u))
    else:
        for i, j, u, original, reversed_ in rows:
            if original == 'yes': result.add(('original', i, j, u))
            if reversed_ == 'yes': result.add(('reverse', i, j, u))
    return result


def remove_once(text, token, label):
    n = text.count(token)
    assert n == 1, (label, token, n)
    return text.replace(token, '', 1)


def archived_case_reference(label, section, full, truth_display):
    """Apply only known layout/data moves before ordered math-token comparison."""
    ref = section[:truth_display.start()]
    spans = [(m.start(), m.end(), '') for m in full]
    for start, end, repl in sorted(spans, reverse=True):
        ref = ref[:start] + repl + ref[end:]
    moved = {
        7: [r'$x_1,\ldots,x_8$', r'$x_9$', r'$x_{10},x_{11},x_{12}$',
            r'$x_1,x_9$', r'$x_8,x_9$', r'$a=(123)$', r'$b=(12)(456)$'],
        21: [r'$x_1,\ldots,x_8$', r'$e_0$', r'$x_9$', r'$e_+$',
             r'$x_{10},x_{11},x_{12}$', r'$e_-$',
             r'$x_1x_{10}x_9=1$', r'$x_{12}x_9x_8=1$',
             r'$x_1x_9x_{10}=1$', r'$x_9x_{12}x_8=1$',
             r'$\langle x_1,x_9\rangle$', r'$\langle x_8,x_9\rangle$',
             r'$a=(123)$', r'$b=(12)(456)$'],
        19: [r'$a=g^i$', r'$b=g^j$', r'$g=(1234)$'],
        24: [r'$|\langle h,b\rangle|=20$'],
    }[label]
    for token in moved:
        ref = remove_once(ref, token, (label, 'shared data moved out of case'))
    if label == 24:
        # D24's shared numbering and four vertex relations now live in A.3.1.
        for token in (r'$e_0$', r'$e_+$', r'$e_-$', r'$x_1,\ldots,x_8$', r'$x_9$', r'$x_{10},x_{11},x_{12}$',
                      r'$x_1x_{10}x_9=1$', r'$x_{12}x_9x_8=1$',
                      r'$x_1x_9x_{10}=1$', r'$x_9x_{12}x_8=1$',
                      r'$\langle x_1,x_9\rangle$', r'$\langle x_8,x_9\rangle$'):
            ref = remove_once(ref, token, (label, 'shared D24 data moved to A.3.1'))
    return ref


def compare_case_math(label, archived, current, full, truth_display):
    expected = archived_case_reference(label, archived, full, truth_display)
    # Current per-case blocks must contain theta words, two reconstruction displays,
    # and the two labeled residual systems, with no full crossing list.
    old_align = [m.group(0) for m in ALIGN.finditer(expected)]
    new_align = [m.group(0) for m in ALIGN.finditer(current)]
    assert len(old_align) == len(new_align) == 3, (label, 'theta + two reconstruction displays', len(old_align), len(new_align))
    assert [re.sub(r'\s+', ' ', x.strip()) for x in old_align] == [
        re.sub(r'\s+', ' ', x.strip()) for x in new_align
    ], (label, 'theta words or reconstruction formulas changed')
    old_eq = re.findall(r'\\begin\{equation\*?\}.*?\\end\{equation\*?\}', expected, re.S)
    new_eq = re.findall(r'\\begin\{equation\*?\}.*?\\end\{equation\*?\}', current, re.S)
    assert len(old_eq) == len(new_eq) == 2, (label, 'two residual systems', len(old_eq), len(new_eq))
    norm = lambda xs: [re.sub(r'\s+', ' ', x.strip()) for x in xs]
    assert norm(old_eq) == norm(new_eq), (label, 'residual equations changed')
    old_mt, new_mt = math_tokens(expected), math_tokens(current)
    assert old_mt == new_mt, (label, 'retained inline assignments or case math changed', [x for x in old_mt if x not in new_mt], [x for x in new_mt if x not in old_mt])
    assert not full_blocks(current, len(CROSSING.findall(full[0].group(1)))), (
        label, 'full crossing display remains in manuscript'
    )


def cycle_to_one_line(cycles, degree):
    image = list(range(1, degree + 1))
    for cyc in re.findall(r'\((\d+)\)', cycles):
        digits = [int(c) for c in cyc]
        assert len(digits) >= 2 and len(set(digits)) == len(digits)
        assert all(1 <= d <= degree for d in digits)
        for here, nxt in zip(digits, digits[1:] + digits[:1]):
            image[here - 1] = nxt
    assert re.search(r'\(\d+\)', cycles), cycles
    return ''.join(map(str, image))


def parse_s6_table(section):
    arrays = re.findall(r'\\begin\{array\}.*?\\end\{array\}', section, re.S)
    candidates = []
    for array in arrays:
        rows = []
        for line in array.splitlines():
            line = line.strip()
            if not line.startswith('D_'): continue
            cells = [cell.strip().rstrip('\\').strip() for cell in line.split('&')]
            if len(cells) != 4: continue
            d = re.fullmatch(r'D_\{?(7|21)\}?' , cells[0])
            ori = re.fullmatch(r'\\text\{(original|reverse)\}', cells[1])
            u = re.fullmatch(r'\((\d+)\)', cells[2])
            h = re.fullmatch(r'\((\d+)\)', cells[3])
            if d and ori and u and h:
                rows.append((int(d.group(1)), ori.group(1),
                             cycle_to_one_line('(' + u.group(1) + ')', 6),
                             cycle_to_one_line('(' + h.group(1) + ')', 6)))
        if rows: candidates.append(rows)
    assert len(candidates) == 1 and len(candidates[0]) == 2, ('S6 combined table rows', candidates)
    return candidates[0]


def parse_s5_table(section):
    arrays = re.findall(r'\\begin\{array\}.*?\\end\{array\}', section, re.S)
    candidates = []
    for array in arrays:
        rows = []
        for line in array.splitlines():
            line = line.strip()
            if not line.startswith(('(', 'D_')): continue
            cells = [cell.strip().rstrip('\\').strip() for cell in line.split('&')]
            if len(cells) != 5: continue
            pair = re.fullmatch(r'D_\{(19|24)\}', cells[0])
            ori = re.fullmatch(r'\\text\{(original|reverse)\}', cells[1])
            ij = re.fullmatch(r'\((\d),(\d)\)', cells[2])
            if pair and ori and ij and all(re.fullmatch(r'\d{5}', x) for x in cells[3:5]):
                label = int(pair.group(1))
                rows.append((label, ori.group(1), int(ij.group(1)), int(ij.group(2)), cells[3], cells[4]))
        if rows: candidates.append(rows)
    assert len(candidates) == 1 and len(candidates[0]) == 9, ('S5 combined table rows', candidates)
    return candidates[0]


def archived_head_rows(label, section, truth_display):
    tail = section[truth_display.end():]
    arrays = re.findall(r'\\begin\{array\}.*?\\end\{array\}', tail, re.S)
    parsed = []
    for array in arrays:
        for line in array.splitlines():
            line = line.strip()
            if not line.startswith(r'\text{'): continue
            cells = [cell.strip().rstrip('\\').strip() for cell in line.split('&')]
            if label == 19 and len(cells) == 7:
                ori = re.fullmatch(r'\\text\{(original|reverse)\}', cells[0])
                ij = re.fullmatch(r'\((\d),(\d)\)', cells[1])
                if ori and ij and all(re.fullmatch(r'\d{5}', x) for x in cells[2:5]):
                    expected_b = r'p^4h' + (r'^2' if ij.group(2) == '2' else '')
                    assert cells[6] == expected_b, ('archived D19 b identity', cells)
                    parsed.append((ori.group(1), int(ij.group(1)), int(ij.group(2)),
                                   cells[2], cells[3], cells[4], int(cells[5])))
            elif label == 24 and len(cells) == 7:
                ori = re.fullmatch(r'\\text\{(original|reverse)\}', cells[0])
                ij = re.fullmatch(r'\((\d),(\d)\)', cells[1])
                cyc = [re.fullmatch(r'\((\d+)\)', x) for x in cells[2:5]]
                if ori and ij and all(cyc) and cells[5] in ('2','3'):
                    expected_b = r'p^4h' + (r'^2' if ij.group(2) == '2' else '')
                    assert cells[6] == expected_b, ('archived D24 b identity', cells)
                    parsed.append((ori.group(1), int(ij.group(1)), int(ij.group(2)),
                                   *(cycle_to_one_line('(' + m.group(1) + ')', 5) for m in cyc),
                                   int(cells[5])))
    expected = 5 if label == 19 else 4
    assert len(parsed) == expected, (label, 'archived successful head table rows', parsed)
    return set(parsed)


def compose(a, b):
    """One-line permutations, rightmost factor acts first."""
    return ''.join(a[int(image) - 1] for image in b)


def inverse(a):
    out = [''] * len(a)
    for i, image in enumerate(a, 1): out[int(image) - 1] = str(i)
    return ''.join(out)


def power(a, n):
    result = ''.join(str(i) for i in range(1, len(a) + 1))
    for _ in range(n): result = compose(a, result)
    return result


def generated_order(generators):
    identity = ''.join(str(i) for i in range(1, len(generators[0]) + 1))
    steps = generators + [inverse(g) for g in generators]
    seen = {identity}
    frontier = [identity]
    while frontier:
        element = frontier.pop()
        for step in steps:
            product = compose(element, step)
            if product not in seen:
                seen.add(product)
                frontier.append(product)
                assert len(seen) <= 120, ('subgroup exceeds S5', len(seen))
    return len(seen)

def order(a):
    result = ''.join(str(i) for i in range(1, len(a) + 1))
    for n in range(1, 121):
        result = compose(a, result)
        if result == ''.join(str(i) for i in range(1, len(a) + 1)): return n
    raise AssertionError(('permutation order bound', a))


def derive_s5_pair(i, j, h):
    """Return p,m from documented identities for g=(1234)."""
    g = cycle_to_one_line('(1234)', 5)
    b = power(g, j)
    p = compose(h, inverse(b)) if j == 1 else compose(power(h, 2), b)
    # m is the unique residue in {2,3} with h p h^-1 = p^m.
    conjugate = compose(compose(h, p), inverse(h))
    candidates = [m for m in (2, 3) if power(p, m) == conjugate]
    assert len(candidates) == 1, ('S5 derived m', i, j, h, p, candidates)
    return p, candidates[0]


def archived_s6_witness(label, section, truth_display):
    tail = section[truth_display.end():]
    m = re.search(r'\$u=\((\d+)\)\$[\s\S]{0,180}?\$h=(?:x_8=)?\((\d+)\)\$', tail)
    assert m, (label, 'archived S6 witness')
    return cycle_to_one_line('(' + m.group(1) + ')', 6), cycle_to_one_line('(' + m.group(2) + ')', 6)


# Archived complete presentations remain the independent geometry source.
archived_sections = {}
archived_tables = {}
for label, (word, signs, path, ref) in DATA.items():
    archived = case_section(archive, ref)
    archived_sections[label] = archived
    theta, crossing_signs, _ = convert(word, signs, path)
    full = full_blocks(archived, len(crossing_signs))
    assert len(full) == 2, (label, 'archived original/reversed crossing displays', len(full))
    truth_display, truth_rows = full_table(archived, label)
    archived_tables[label] = (truth_display, truth_rows, full)

    expected_vertices = []
    for reversed_vertices, edge_words in ((False, theta), (True, [edge[::-1] for edge in theta])):
        rels, _ = presentation(edge_words, crossing_signs, reversed_vertices)
        expected_vertices.extend(rels[-2:])
    actual_vertices = vertex_relators(archived)
    assert len(actual_vertices) == 4 and [cyclic(v) for v in actual_vertices] == [cyclic(v) for v in expected_vertices], (
        label, 'archived four vertex relators'
    )
    for reversed_vertices, block in enumerate(full):
        edge_words = [edge[::-1] for edge in theta] if reversed_vertices else theta
        rels, _ = presentation(edge_words, crossing_signs, bool(reversed_vertices))
        assert crossings_in_block(block.group(1)) == [cyclic(w) for w in rels[:-2]], (
            label, 'archived crossing relations', reversed_vertices
        )
    print(label, 'archived crossings and four vertex relators match geometry')

    current = current_case(label)
    compare_case_math(label, archived, current, full, truth_display)
    print(label, 'theta words, assignments, reconstruction, and reduced systems preserved')

# S6 shared data occurs in A.3.1 and is checked against both archived diagrams.
a31 = tex.split(r'\subsubsection{Computing the representations}', 1)[1].split(r'\subsection{The $S_6$ calculations}', 1)[0]
shared_vertices = vertex_relators(a31)
# A.3.1 contains all four shared relations; check each textual count.
assert a31.count(r'$x_1x_{10}x_9=1$') == 1 and a31.count(r'$x_{12}x_9x_8=1$') == 1
assert a31.count(r'$x_1x_9x_{10}=1$') == 1 and a31.count(r'$x_9x_{12}x_8=1$') == 1
assert len(shared_vertices) == 4, ('S6 shared vertex relations', len(shared_vertices))
for label in (7, 21, 24):
    expected = vertex_relators(archived_sections[label])
    assert len(expected) == 4 and [cyclic(x) for x in shared_vertices] == [cyclic(x) for x in expected], (
        label, 'shared S6 vertex relations differ from archived presentation'
    )
for token in (r'$x_1,\ldots,x_8$', r'$x_9$', r'$x_{10},x_{11},x_{12}$',
              r'$\langle x_1,x_9\rangle$', r'$\langle x_8,x_9\rangle$'):
    assert token in math_tokens(a31), ('missing shared S6 datum', token)
assert r'$a=(123)$' in math_tokens(group_header(6)) and r'$b=(12)(456)$' in math_tokens(group_header(6)), 'explicit S6 normalization missing'
for label in (7, 21, 24):
    assert len(vertex_relators(current_case(label))) == 0, (label, 'S6 shared vertex relations repeated in case')
for label in (7, 21):
    old_tokens = math_tokens(archived_sections[label])
    for token in (r'$x_1,\ldots,x_8$', r'$x_9$', r'$x_{10},x_{11},x_{12}$'):
        assert token in old_tokens, (label, 'shared numbering absent from archive', token)

# Match the merged tables to archived exhaustive positives and archived head data.
s6_rows = parse_s6_table(group_section(6))
s6_expected = {
    (7, 'reverse', cycle_to_one_line('(246)', 6), cycle_to_one_line('(346)', 6)),
    (21, 'original', cycle_to_one_line('(143)', 6), cycle_to_one_line('(365)', 6)),
}
assert set(s6_rows) == s6_expected and len(s6_rows) == 2, ('S6 merged successful table', s6_rows)
for label in (7, 21):
    _, truth_rows, _ = archived_tables[label]
    assert successful_set(label, truth_rows) == {
        (ori, u) for d, ori, u, h in s6_rows if d == label
    }, (label, 'S6 successful rows versus archived exhaustive table')
    expected_u, expected_h = archived_s6_witness(label, archived_sections[label], archived_tables[label][0])
    current_row = next(row for row in s6_rows if row[0] == label)
    assert current_row[2:] == (expected_u, expected_h), (label, 'S6 witness/head data mismatch')
    orientation_counts = (sum(1 for x in successful_set(label, truth_rows) if x[0] == 'original'),
                          sum(1 for x in successful_set(label, truth_rows) if x[0] == 'reverse'))
    assert orientation_counts == tuple(sum(1 for row in s6_rows if row[0] == label and row[1] == ori)
                                       for ori in ('original', 'reverse'))

s5_section = group_section(5)
s5_header_tokens = math_tokens(group_header(5))
for token in (r'$a=g^i$', r'$b=g^j$', r'$g=(1234)$'):
    assert token in s5_header_tokens, ('missing shared S5 normalization', token)
s5_tokens = math_tokens(s5_section)
for token in (r'$p=hb^{-1}$', r'$p=h^2b$', r'$b=p^4h^j$'):
    assert token in s5_tokens, ('missing shared S5 table identity', token)
assert r'$hph^{-1}\in\{p^2,p^3\}$' in s5_tokens, 'missing S5 conjugation alternatives'
assert 'the $S_5$ table uses one-line notation' in ' '.join(tex.split()), 'S5 one-line convention missing'
s5_rows = parse_s5_table(s5_section)

# Check every S5 row's actual permutation identities, including shared b=p^4 h^j.
identity = '12345'
g = cycle_to_one_line('(1234)', 5)
derived_rows = []
for d, ori, i, j, u, h in s5_rows:
    p, m = derive_s5_pair(i, j, h)
    derived_rows.append((d, ori, i, j, u, h, p, m))
    b = power(g, j)
    expected_p = compose(h, inverse(b)) if j == 1 else compose(power(h, 2), b)
    assert p == expected_p, (d, ori, i, j, 'p definition', p, expected_p)
    assert compose(power(p, 4), power(h, j)) == b, (d, ori, i, j, 'b=p^4 h^j')
    assert compose(compose(h, p), inverse(h)) == power(p, m), (d, ori, i, j, 'hph^-1=p^m')
    assert order(p) == 5 and order(h) == 4 and m in (2, 3), (d, ori, i, j, 'S5 orders')
    assert generated_order([h, b]) == 20, (d, ori, i, j, 'head subgroup order')
    assert u.isdigit() and len(u) == 5 and set(u) == set('12345')
    assert h.isdigit() and p.isdigit()
assert len(derived_rows) == 9
for label in (19, 24):
    archived = archived_head_rows(label, archived_sections[label], archived_tables[label][0])
    current = {(ori, i, j, u, h, p, m) for d, ori, i, j, u, h, p, m in derived_rows if d == label}
    assert current == archived, (label, 'derived S5 tuples versus archived head rows', current, archived)
print('Merged S6/S5 tables match archive; all nine S5 permutation identities pass')

# Preserve the independent row-by-row table audit for the two new pairs.
for label in (7, 19):
    _, table, _ = archived_tables[label]
    rows = [r for r in new if r['label'] == label]
    if label == 7:
        for textrow, a, b in zip(table, rows[0]['table'], rows[1]['table']):
            assert textrow == (a['u'], 'yes' if a['relations'] else 'no',
                               'yes' if b['relations'] else 'no')
    else:
        for textrow, a, b in zip(table, rows[0]['table'], rows[1]['table']):
            assert textrow == (str(a['ij'][0]), str(a['ij'][1]), a['u'],
                               'yes' if a['relations'] else 'no',
                               'yes' if b['relations'] else 'no')
    print(label, 'archived exhaustive table matches independent enumeration')


# Summary count table is the single source for the four orientation counts.
count_tables = re.findall(r'\\begin\{tabular\}\{c c c c c\}(.*?)\\end\{tabular\}', tex[tex.index(r'\subsection{Representations of the theta-graph complements}'):], re.S)
count_rows = []
for table in count_tables:
    for line in table.splitlines():
        cells = [cell.strip().rstrip('\\').strip() for cell in line.split('&')]
        if len(cells) != 5: continue
        pair = re.fullmatch(r'\$D_\{?(7|19|21|24)\}?\$', cells[0])
        group = re.fullmatch(r'\$S_([56])\$', cells[1])
        orders = re.fullmatch(r'\$\(([^)]*)\)\$', cells[2])
        nums = [re.fullmatch(r'\$(\d+)\$', cell) for cell in cells[3:5]]
        if pair and group and orders and all(nums):
            label_num = int(pair.group(1))
            pair_name = {7:'5_7,5_{421}',19:'5_{19},5_{796}',21:'5_{21},5_{814}',24:'5_{24},5_{891}'}[label_num]
            count_rows.append((pair_name, int(group.group(1)), orders.group(1), int(nums[0].group(1)), int(nums[1].group(1))))
expected_counts = {('5_7,5_{421}',6,'18,24',0,1), ('5_{19},5_{796}',5,'4,20',2,3), ('5_{21},5_{814}',6,'18,24',1,0), ('5_{24},5_{891}',5,'4,20',1,3)}
assert set(count_rows) == expected_counts and len(count_rows) == 4, ('summary count table', count_rows)
for pair, label, group_orders, original_count, reverse_count in count_rows:
    number = {'5_7,5_{421}':7, '5_{19},5_{796}':19, '5_{21},5_{814}':21, '5_{24},5_{891}':24}[pair]
    _, rows, _ = archived_tables[number]
    vals = (sum(1 for x in successful_set(number, rows) if x[0] == 'original'), sum(1 for x in successful_set(number, rows) if x[0] == 'reverse'))
    assert vals == (original_count, reverse_count), (number, 'summary table versus archived exhaustive successes', vals)
    if label == 6:
        retained = sum(1 for row in s6_rows if row[0] == number and row[1] == 'original'), sum(1 for row in s6_rows if row[0] == number and row[1] == 'reverse')
    else:
        retained = sum(1 for row in s5_rows if row[0] == number and row[1] == 'original'), sum(1 for row in s5_rows if row[0] == number and row[1] == 'reverse')
    assert retained == (original_count, reverse_count), (number, 'summary count versus retained success table', retained)
print('Summary count table has four correct rows matching archived exhaustive successes')
