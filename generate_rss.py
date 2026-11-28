"""Build only feed.xml from public YAML. No network or credentials required."""
import argparse
import email.utils
import pathlib
import xml.etree.ElementTree as ET
import yaml

IT = 'http://www.itunes.com/dtds/podcast-1.0.dtd'
ATOM = 'http://www.w3.org/2005/Atom'
CONTENT = 'http://purl.org/rss/1.0/modules/content/'
for prefix, uri in [('itunes', IT), ('atom', ATOM), ('content', CONTENT)]:
    ET.register_namespace(prefix, uri)


def load(path):
    return yaml.safe_load(pathlib.Path(path).read_text(encoding='utf-8'))


def check(data):
    p, episodes = data['podcast'], data['episodes']
    for key in ('title', 'description', 'author', 'language', 'feed_url', 'image', 'link'):
        if not isinstance(p.get(key), str) or not p[key].strip():
            raise ValueError(f'Missing podcast {key}')
    if p['type'] not in ('serial', 'episodic'):
        raise ValueError('Invalid podcast type')
    seen = set()
    for e in episodes:
        for key in ('guid', 'title', 'description', 'pub_date', 'audio_url', 'image'):
            if not isinstance(e.get(key), str) or not e[key].strip():
                raise ValueError(f'Missing episode {key}')
        if e['guid'] in seen:
            raise ValueError('Duplicate GUID')
        seen.add(e['guid'])
        date = email.utils.parsedate_to_datetime(e['pub_date'])
        if date.tzinfo is None:
            raise ValueError('Publication date must include timezone')
        if e['type'] not in ('full', 'trailer', 'bonus'):
            raise ValueError('Invalid episode type')
        for key in ('length', 'duration'):
            if type(e.get(key)) is not int or e[key] <= 0:
                raise ValueError(f'Invalid {key}')
        for key in ('season', 'episode'):
            if key in e and (type(e[key]) is not int or e[key] < 1):
                raise ValueError(f'Invalid {key}')
        if e.get('explicit') not in (True, False):
            raise ValueError('explicit must be a boolean')
    return data


def generate(data, output):
    check(data)
    p = data['podcast']
    root = ET.Element('rss', version='2.0')
    channel = ET.SubElement(root, 'channel')

    def add(parent, tag, value):
        ET.SubElement(parent, tag).text = str(value)

    for tag in ('title', 'description', 'link', 'language', 'copyright'):
        add(channel, tag, p[tag])
    ET.SubElement(channel, f'{{{ATOM}}}link', href=p['feed_url'], rel='self', type='application/rss+xml')
    for tag, value in [('type', p['type']), ('author', p['author']), ('explicit', str(p['explicit']).lower())]:
        add(channel, f'{{{IT}}}{tag}', value)
    owner = ET.SubElement(channel, f'{{{IT}}}owner')
    add(owner, f'{{{IT}}}name', p['author'])
    if p.get('owner_email'):
        add(owner, f'{{{IT}}}email', p['owner_email'])
    ET.SubElement(channel, f'{{{IT}}}image', href=p['image'])
    image = ET.SubElement(channel, 'image')
    for tag, value in [('url', p['image']), ('title', p['title']), ('link', p['link'])]:
        add(image, tag, value)
    for subcategory in p['categories']:
        cat = ET.SubElement(channel, f'{{{IT}}}category', text='Fiction')
        ET.SubElement(cat, f'{{{IT}}}category', text=subcategory)
    episodes = sorted(data['episodes'], key=lambda e: email.utils.parsedate_to_datetime(e['pub_date']), reverse=True)
    if episodes:
        add(channel, 'lastBuildDate', episodes[0]['pub_date'])
    for e in episodes:
        item = ET.SubElement(channel, 'item')
        add(item, f'{{{IT}}}author', p['author'])
        for tag, value in [('title', e['title']), ('description', e['description']), ('pubDate', e['pub_date'])]:
            add(item, tag, value)
        if e.get('link'):
            add(item, 'link', e['link'])
        ET.SubElement(item, 'guid', isPermaLink='false').text = e['guid']
        ET.SubElement(item, 'enclosure', url=e['audio_url'], length=str(e['length']), type='audio/mpeg')
        add(item, f'{{{CONTENT}}}encoded', e['description'])
        for tag, value in [('duration', e['duration']), ('episodeType', e['type']), ('explicit', str(e['explicit']).lower())]:
            add(item, f'{{{IT}}}{tag}', value)
        for key in ('season', 'episode'):
            if key in e:
                add(item, f'{{{IT}}}{key}', e[key])
        ET.SubElement(item, f'{{{IT}}}image', href=e['image'])
    ET.indent(root)
    output = pathlib.Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(output, encoding='utf-8', xml_declaration=True)
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--metadata', default='podcast.yaml')
    parser.add_argument('--output', default='_site/feed.xml')
    args = parser.parse_args()
    print(generate(load(args.metadata), args.output))
