"""Point Sliding Thought photo/file links at local copies in assets/notes. Usage: python3 -I localize.py REPO"""
import sys, os, re, glob
repo = sys.argv[1]
pat = re.compile(r'https?://slidingthought\.(?:wordpress\.com/wp-content/uploads|files\.wordpress\.com)/(\d{4})/(\d{2})/([^"\'\s<>?#]+)(?:\?[^"\'\s<>#]*)?')
used, missing = set(), {}
files = glob.glob(os.path.join(repo, '_posts/sliding-thought/*.html')) + [os.path.join(repo, p) for p in
         ('research/washington-state-and-landslides/index.html', 'index.html', '_data/topics.yml')]
for f in files:
    s = open(f, encoding='utf-8').read()
    def rep(m):
        y, mo, name = m.groups()
        local = os.path.join(repo, 'assets/notes', y, mo, name)
        if os.path.isfile(local):
            used.add('%s/%s/%s' % (y, mo, name))
            return '/assets/notes/%s/%s/%s' % (y, mo, name)
        missing.setdefault(m.group(0), []).append(os.path.basename(f))
        return m.group(0)
    new = pat.sub(rep, s)
    if new != s:
        open(f, 'w', encoding='utf-8').write(new)
have = {os.path.relpath(p, os.path.join(repo, 'assets/notes')) for p in glob.glob(os.path.join(repo, 'assets/notes/*/*/*'))}
print('linked files:', len(used))
print('missing:', len(missing)); [print('  ', k, v) for k, v in missing.items()]
print('uploaded but unused:', sorted(have - used))
