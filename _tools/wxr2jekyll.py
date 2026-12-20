"""Convert a WordPress export (WXR .xml) into Jekyll _posts for wildgoatgeology.
Usage: python3 -I wxr2jekyll.py EXPORT.xml REPO_DIR [MEDIA_DIR]
Writes REPO_DIR/_posts/*.html, prints a report. Comments are left out.
If MEDIA_DIR holds the media library (YYYY/MM/file), images are copied to
REPO_DIR/assets/notes/YYYY/MM/ and linked locally; otherwise original URLs stay."""
import sys, os, re, html, shutil, json
import xml.etree.ElementTree as ET

NS = {'content': 'http://purl.org/rss/1.0/modules/content/',
      'wp': None, 'excerpt': 'http://wordpress.org/export/1.2/excerpt/'}

def find_ns(root):
    for k, v in re.findall(r'xmlns:(\w+)="([^"]+)"', open(sys.argv[1], encoding='utf-8').read(5000)):
        NS[k] = v

def autop(text):
    # minimal wpautop: blank-line separated blocks become <p>, single newlines <br>
    text = text.replace('\r\n', '\n').strip()
    blocks = re.split(r'\n\s*\n', text)
    block_tags = re.compile(r'^\s*<(p|div|ul|ol|li|h[1-6]|blockquote|table|figure|pre|hr|iframe|!--)', re.I)
    out = []
    for b in blocks:
        b = b.strip()
        if not b:
            continue
        if block_tags.match(b):
            out.append(b)
        else:
            out.append('<p>' + re.sub(r'(?<!>)\n', '<br>\n', b) + '</p>')
    return '\n\n'.join(out)

def caption(m):
    attrs, inner = m.group(1), m.group(2)
    align = re.search(r'align="(\w+)"', attrs)
    cap_attr = re.search(r'caption="([^"]*)"', attrs)
    mimg = re.match(r'\s*((?:<a[^>]*>)?\s*<img[^>]*>\s*(?:</a>)?)(.*)$', inner, re.S)
    media, cap = (mimg.group(1), mimg.group(2).strip()) if mimg else (inner, '')
    if not cap and cap_attr:
        cap = cap_attr.group(1)
    cls = ' class="%s"' % align.group(1) if align else ''
    return '<figure%s>%s<figcaption>%s</figcaption></figure>' % (cls, media.strip(), cap) if cap else '<figure%s>%s</figure>' % (cls, media.strip())

def shortcodes(body, attach):
    def yt(m):
        url = html.unescape(m.group(1))
        vid = re.search(r'[?&]v=([\w-]{6,})', url)
        if not vid:
            return '<p><a href="%s">Video</a></p>' % html.escape(url)
        return ('<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/%s" title="Video" '
                'loading="lazy" allowfullscreen></iframe></div>' % vid.group(1))
    body = re.sub(r'\[youtube=([^\]]+)\]', yt, body)
    def gm(m):
        url = html.unescape(m.group(1)).replace('http://', 'https://')
        url = re.sub(r'&(w|h)=\d+', '', url).replace('&output=embed', '')
        return '<p class="old-map"><a href="%s">Google map</a></p>' % html.escape(url)
    body = re.sub(r'\[googlemaps ([^\]]+)\]', gm, body)
    def gal(m):
        ids = re.search(r'ids="([\d,\s]+)"', m.group(1))
        imgs = [attach.get(i.strip()) for i in (ids.group(1).split(',') if ids else [])]
        figs = ''.join('<a href="%s"><img src="%s" alt="" loading="lazy"></a>' % (u, u) for u in imgs if u)
        return '<div class="gallery">%s</div>' % figs
    body = re.sub(r'\[gallery([^\]]*)\]', gal, body)
    return body

def internal_links(body):
    return re.sub(r'https?://slidingthought\.wordpress\.com/(\d{4}/\d{2}/\d{2}/[^/"\s]+/?)(?=")',
                  lambda m: '/sliding-thought/' + m.group(1).rstrip('/') + '/', body)

def convert(body, attach):
    body = re.sub(r'\[caption([^\]]*)\](.*?)\[/caption\]', caption, body, flags=re.S)
    body = shortcodes(body, attach)
    body = internal_links(body)
    return autop(body)

def la_date(d):
    # keep the blog's shown wall-clock date and time, labelled with the site's zone
    from datetime import datetime
    from zoneinfo import ZoneInfo
    dt = datetime.strptime(d, '%Y-%m-%d %H:%M:%S').replace(tzinfo=ZoneInfo('America/Los_Angeles'))
    return dt.strftime('%Y-%m-%d %H:%M:%S %z')

def main():
    src, repo = sys.argv[1], sys.argv[2]
    media = sys.argv[3] if len(sys.argv) > 3 else None
    find_ns(None)
    root = ET.parse(src).getroot()
    wp = '{%s}' % NS['wp']
    posts_dir = os.path.join(repo, '_posts'); os.makedirs(posts_dir, exist_ok=True)
    attach = {it.findtext(wp + 'post_id'): it.findtext(wp + 'attachment_url')
              for it in root.iter('item') if it.findtext(wp + 'post_type') == 'attachment'}
    report = {'posts': 0, 'skipped': [], 'images': [], 'missing_images': [], 'shortcodes_left': []}
    for item in root.iter('item'):
        if item.findtext(wp + 'post_type') != 'post':
            continue
        status = item.findtext(wp + 'status')
        title = item.findtext('title') or ''
        if status != 'publish':
            report['skipped'].append((title, status)); continue
        date = item.findtext(wp + 'post_date')
        slug = item.findtext(wp + 'post_name') or 'post'
        link = item.findtext('link') or ''
        cats = [c.text for c in item.findall('category') if c.get('domain') == 'category' and c.text]
        tags = [c.text for c in item.findall('category') if c.get('domain') == 'post_tag' and c.text]
        body = item.findtext('{%s}encoded' % NS['content']) or ''
        body = convert(body, attach)
        def fix_url(mu):
            url = mu.group(0)
            clean = url.split('?')[0]
            mm = re.search(r'(?:/wp-content/uploads|/files|\.files\.wordpress\.com)/(\d{4})/(\d{2})/([^/"\']+)$', clean)
            if not mm:
                return url
            y, mo, fn = mm.groups()
            report['images'].append(clean)
            if media:
                cand = os.path.join(media, y, mo, fn)
                if os.path.exists(cand):
                    dest = os.path.join(repo, 'assets', 'notes', y, mo); os.makedirs(dest, exist_ok=True)
                    shutil.copy2(cand, os.path.join(dest, fn))
                    return '/assets/notes/%s/%s/%s' % (y, mo, fn)
                report['missing_images'].append(clean)
            return url
        body = re.sub(r'https?://[^"\'\s<>]+?\.(?:jpe?g|png|gif|webp)(?:\?[^"\'\s<>]*)?', fix_url, body, flags=re.I)
        left = re.findall(r'\[(?:/?\w+)[^\]]*\]', body)
        left = [s for s in left if re.match(r'\[/?(youtube|gallery|embed|audio|video|googlemaps|vimeo|caption|slideshow)', s)]
        if left: report['shortcodes_left'].append((title, left[:5]))
        fm = ['---', 'layout: post', 'title: %s' % json.dumps(html.unescape(title)),
              'date: %s' % la_date(date), 'categories: %s' % json.dumps(cats),
              'original_url: %s' % json.dumps(link)]
        if tags: fm.append('tags: %s' % json.dumps(tags))
        fm.append('---')
        fname = '%s-%s.html' % (date[:10], slug)
        with open(os.path.join(posts_dir, fname), 'w', encoding='utf-8') as f:
            f.write('\n'.join(fm) + '\n' + body + '\n')
        report['posts'] += 1
    report['images'] = len(set(report['images']))
    print(json.dumps(report, indent=1))

if __name__ == '__main__':
    main()
