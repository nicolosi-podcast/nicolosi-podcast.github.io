"""Inspect original MP3; upload and update metadata only with interactive approval.

Draft YAML stays outside the public repository. Required fields: title,
description, pub_date (RFC 2822 with timezone), type, explicit; optional season,
episode, image (public HTTPS URL). Defaults to review only; --publish asks for
approval. This never pushes Git or deploys RSS.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import uuid
from urllib.parse import quote
import yaml
from generate_rss import load, check


def inspect_audio(path):
    probe = json.loads(subprocess.check_output([
        os.environ.get('FFPROBE', 'ffprobe'), '-v', 'error', '-show_format',
        '-show_streams', '-of', 'json', str(path)], text=True, encoding='utf-8'))
    streams = [s for s in probe['streams'] if s['codec_type'] == 'audio']
    if len(streams) != 1 or streams[0]['codec_name'] != 'mp3':
        raise ValueError('Expected exactly one MP3 audio stream')
    stream = streams[0]
    result = subprocess.run([
        os.environ.get('FFMPEG', 'ffmpeg'), '-hide_banner', '-nostats', '-v', 'info',
        '-i', str(path), '-map', '0:a:0', '-af',
        'loudnorm=I=-16:TP=-1:LRA=11:print_format=json', '-f', 'null', '-'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', check=True)
    matches = re.findall(r'\{\s*"input_i".*?\}', result.stderr, re.S)
    if not matches:
        raise ValueError('FFmpeg did not return loudness measurements')
    loudness = json.loads(matches[-1])
    bitrate = int(stream.get('bit_rate') or probe['format']['bit_rate'])
    lufs, peak = float(loudness['input_i']), float(loudness['input_tp'])
    if not math.isfinite(lufs) or not math.isfinite(peak):
        raise ValueError('Audio is silent or loudness measurement failed')
    channels = int(stream['channels'])
    target = -19 if channels == 1 else -16
    warnings = []
    if abs(lufs - target) > 1:
        warnings.append(f'LUFS {lufs}: suggested target {target} +/- 1')
    if peak > -1:
        warnings.append(f'True peak {peak} dBTP exceeds suggested -1 dBTP')
    if not 64000 <= bitrate <= 320000:
        warnings.append(f'Check bitrate: {bitrate} bit/s')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {'length': path.stat().st_size,
            'duration': math.ceil(float(probe['format']['duration'])),
            'sha256': digest, 'audio_check': {'lufs': lufs, 'true_peak_dbtp': peak,
            'bitrate': bitrate, 'channels': channels}, 'warnings': warnings}


def write_yaml(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding='utf-8')
    os.replace(temporary, path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audio', type=Path)
    parser.add_argument('--draft', type=Path, required=True)
    parser.add_argument('--metadata', type=Path, default=Path('podcast.yaml'))
    parser.add_argument('--history', type=Path, default=Path('published.yaml'))
    parser.add_argument('--publish', action='store_true')
    args = parser.parse_args()
    audio = args.audio.resolve()
    if audio.suffix.lower() != '.mp3':
        raise ValueError('Only original .mp3 files are accepted; no transcoding')
    data, history, draft = load(args.metadata), load(args.history), load(args.draft)
    allowed = {'title', 'description', 'pub_date', 'type', 'explicit', 'season', 'episode', 'image', 'link'}
    if set(draft) - allowed:
        raise ValueError('Unknown draft fields; GUID and media identity are generated automatically')
    measured = inspect_audio(audio)
    if any(e['sha256'] == measured['sha256'] for e in history.values()):
        raise ValueError('This audio already has a GUID. Do not create a duplicate episode.')
    storage = data['storage']
    guid = str(uuid.uuid4())
    key = guid + '.mp3'
    entry = dict(draft, guid=guid, image=draft.get('image', data['podcast']['image']),
                 audio_url=storage['public_base_url'].rstrip('/') + '/' + quote(key),
                 **{k: v for k, v in measured.items() if k != 'warnings'})
    data['episodes'].append(entry)
    check(data)
    print(json.dumps({'episode': entry, 'warnings': measured['warnings'],
                      'bucket': storage['bucket'], 'key': key}, ensure_ascii=False, indent=2))
    if not args.publish:
        print('REVIEW ONLY. No uploads or metadata changes. Re-run with --publish for approval.')
        return
    confirmation = f'PUBLISH {guid}'
    if input(f'Upload original audio and add this episode? Type {confirmation}: ').strip() != confirmation:
        raise SystemExit('Cancelled; no changes')
    # Never allow concurrent metadata writers. A stale lock requires inspection.
    lock = args.metadata.with_suffix('.lock')
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        import boto3
        from botocore.exceptions import ClientError
        # boto3 uses standard environment variables or a local AWS profile.
        # Keys must never be written in YAML, source files or GitHub Actions.
        client = boto3.client('s3', endpoint_url=storage['endpoint_url'], region_name=storage['region'])
        try:
            client.head_object(Bucket=storage['bucket'], Key=key)
        except ClientError as exc:
            if exc.response['ResponseMetadata']['HTTPStatusCode'] != 404:
                raise
        else:
            raise ValueError('Object exists; refusing to overwrite')
        with audio.open('rb') as body:
            client.put_object(Bucket=storage['bucket'], Key=key, Body=body,
                              ContentType='audio/mpeg', StorageClass='STANDARD',
                              Metadata={'sha256': measured['sha256']}, IfNoneMatch='*')
        # Verify uploaded bytes before putting the new episode in metadata.
        response = client.get_object(Bucket=storage['bucket'], Key=key)
        digest = hashlib.sha256()
        with response['Body'] as body:
            for block in iter(lambda: body.read(1024 * 1024), b''):
                digest.update(block)
        if digest.hexdigest() != measured['sha256']:
            raise ValueError('Uploaded checksum differs; metadata not changed')
        # Refresh after the interactive review; refuse concurrent manual edits.
        current = load(args.metadata)
        if current != dict(data, episodes=data['episodes'][:-1]) or load(args.history) != history:
            raise ValueError('Metadata changed during review; uploaded object retained for recovery')
        history[guid] = {k: entry[k] for k in ('pub_date', 'sha256')}
        # History first: interrupted write cannot publish an unregistered identity.
        write_yaml(args.history, history)
        write_yaml(args.metadata, data)
        print('Upload verified; YAML updated. RSS is NOT deployed. Review the diff, then approve deployment.')
    finally:
        os.close(fd)
        lock.unlink()


if __name__ == '__main__':
    main()
