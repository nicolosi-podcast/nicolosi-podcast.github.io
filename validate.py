"""Validate generated RSS, immutable identity history, HEAD and byte ranges."""
import argparse
import hashlib
import json
import pathlib
import urllib.request
import xml.etree.ElementTree as ET
from generate_rss import load, check, IT, ATOM


def require(condition, message):
    if not condition:
        raise ValueError(message)


def request(url, method='GET', headers=None):
    require(url.startswith('https://'), f'HTTPS required: {url}')
    return urllib.request.urlopen(urllib.request.Request(url, method=method, headers=headers or {}), timeout=60)


def validate(feed, metadata, history, offline=False, full_hash=False):
    data = check(load(metadata))
    identities = load(history)
    channel = ET.parse(feed).getroot().find('channel')
    require(channel is not None, 'Missing channel')
    require(channel.findtext('title') == data['podcast']['title'], 'Title changed')
    require(channel.findtext(f'{{{IT}}}type') == data['podcast']['type'], 'Wrong podcast type')
    require(channel.find(f'{{{ATOM}}}link').get('href') == data['podcast']['feed_url'], 'Wrong RSS URL')
    require(channel.find(f'{{{IT}}}new-feed-url') is None, 'Do not redirect new RSS to Mave')
    items = channel.findall('item')
    require(len(items) == len(data['episodes']), 'Episode count mismatch')
    by_guid = {i.findtext('guid'): i for i in items}
    require(len(by_guid) == len(items), 'Duplicate GUID')
    report = []
    for e in data['episodes']:
        guid = e['guid']
        require(guid in identities, f'GUID missing in identity history: {guid}')
        identity = identities[guid]
        require(identity['pub_date'] == e['pub_date'], f'Published date changed: {guid}')
        revisions = identity.get('audio_revisions', [])
        expected_hash = identity['sha256']
        for revision in revisions:
            require(revision.get('user_approved') is True and bool(revision.get('reason')), 'Audio revision needs explicit approval and reason')
            require(revision.get('previous_sha256') == expected_hash, 'Broken audio revision history')
            expected_hash = revision['sha256']
        require(expected_hash == e['sha256'], f'Audio replacement needs explicit approved revision: {guid}')
        if revisions:
            require(revisions[-1]['audio_url'] == e['audio_url'], 'Approved revision URL mismatch')
        item = by_guid.get(guid)
        require(item is not None, f'Missing item {guid}')
        require(item.findtext('pubDate') == e['pub_date'], 'Date mismatch')
        require(item.find('guid').get('isPermaLink') == 'false', 'GUID must not be a permalink')
        enc = item.find('enclosure')
        require(enc is not None and enc.get('url') == e['audio_url'], 'Enclosure mismatch')
        require(enc.get('length') == str(e['length']) and enc.get('type') == 'audio/mpeg', 'Wrong enclosure attributes')
        require(item.findtext(f'{{{IT}}}episodeType') == e['type'], 'Episode type mismatch')
        if offline:
            continue
        with request(e['audio_url'], 'HEAD') as response:
            require(response.status == 200, 'HEAD must return 200')
            require(int(response.headers['Content-Length']) == e['length'], 'Wrong remote length')
            require(response.headers.get_content_type() == 'audio/mpeg', 'Wrong MP3 MIME type')
        start = min(100000, e['length'] // 2)
        end = min(start + 1023, e['length'] - 1)
        with request(e['audio_url'], headers={'Range': f'bytes={start}-{end}'}) as response:
            require(response.status == 206, 'Server must support Range (206)')
            require(response.headers.get('Content-Range') == f'bytes {start}-{end}/{e["length"]}', 'Wrong Content-Range')
            require(len(response.read()) == end - start + 1, 'Wrong range body size')
        if full_hash:
            with request(e['audio_url']) as response:
                digest = hashlib.sha256()
                while block := response.read(1024 * 1024):
                    digest.update(block)
            require(digest.hexdigest() == e['sha256'], 'Remote audio differs from original')
        report.append({'guid': guid, 'head': 200, 'range': 206, 'hash_verified': full_hash})
    if not offline:
        for url in {data['podcast']['image']} | {e['image'] for e in data['episodes']}:
            with request(url, 'HEAD') as response:
                require(response.status == 200, 'Cover unavailable')
                require(response.headers.get_content_type() in ('image/jpeg', 'image/png'), 'Wrong cover MIME type')
    print(json.dumps({'valid': True, 'episodes': len(items), 'offline': offline, 'media': report}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--feed', default='_site/feed.xml')
    parser.add_argument('--metadata', default='podcast.yaml')
    parser.add_argument('--history', default='published.yaml')
    parser.add_argument('--offline', action='store_true')
    parser.add_argument('--full-hash', action='store_true')
    args = parser.parse_args()
    validate(args.feed, args.metadata, args.history, args.offline, args.full_hash)
