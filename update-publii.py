#!/usr/bin/env python3
"""
publii version bump: feed -> tag & commit -> generated-sources.json -> manifest & metainfo.
"""
import datetime
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

APP_ID = 'net.tidycustoms.Publii'
MANIFEST = Path(APP_ID + '.yml')
METAINFO = Path(APP_ID + '.metainfo.xml')
SOURCES = Path('generated-sources.json')
FEED = 'https://notifications.getpublii.com/updates-linux.json'
UPSTREAM = 'GetPublii/Publii'
USER_AGENT = 'publii-flatpak-updater'


def fetch(url, retries=3):
    """
    http get as text, retried - both hosts hiccup too often
    """
    last = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=30) as resp:
                return resp.read().decode('utf-8')
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
    raise SystemExit('could not fetch %s: %s' % (url, last))


def run(cmd, **kwargs):
    result = subprocess.run(cmd, **kwargs)
    if result.returncode != 0:
        raise SystemExit('%s exited with %d' % (cmd[0], result.returncode))
    return result


def require_tools(*tools):
    missing = [t for t in tools if shutil.which(t) is None]
    if missing:
        raise SystemExit('missing: ' + ', '.join(missing))


def current_version():
    m = re.search(r'(?m)^\s*tag:\s*(\S+)\s*$', MANIFEST.read_text(encoding='utf-8'))
    if not m:
        raise SystemExit('no tag: line found in the manifest')
    tag = m.group(1)
    return tag, tag.removeprefix('v.').split('-build-')[0]


def latest_upstream():
    feed = json.loads(fetch(FEED))
    publii = feed.get('publii', feed)
    version = publii.get('version')
    if not version:
        raise SystemExit('feed returned no version')
    return (version, publii.get('build'),
            publii.get('description') or '',
            (publii.get('links') or {}).get('releaseNotes') or '')


def resolve_tag(version, build):
    """
    tag scheme is inconsistent (yay) usually v.<version>-build-<build>, sometimes
    just v.<version>. most specific first
    """
    tags = json.loads(fetch(
        'https://api.github.com/repos/%s/tags?per_page=100' % UPSTREAM))
    by_name = {t['name']: t['commit']['sha'] for t in tags}
    for want in ('v.%s-build-%s' % (version, build), 'v.%s' % version):
        if want in by_name:
            return want, by_name[want]
    prefix = 'v.%s-build-' % version
    for name, sha in by_name.items():
        if name.startswith(prefix):
            return name, sha
    raise SystemExit('no tag found for %s' % version)


def check_password_storage(src):
    """
    upstream @napi-rs/keyring has no secret portal so we need to patch and make
    sure it doesn't break without a notice
    """
    wrapper = Path('app/back-end/helpers/password-storage.js')
    if not (src / wrapper).exists():
        raise SystemExit('%s is gone, the secret portal patch needs rewriting' % wrapper)

    elsewhere = []
    for path in sorted((src / 'app').rglob('*')):
        if path.suffix not in ('.js', '.cjs', '.mjs', '.ts', '.vue') or 'node_modules' in path.parts:
            continue
        rel = path.relative_to(src)
        if rel == wrapper:
            continue
        if '@napi-rs/keyring' in path.read_text(encoding='utf-8', errors='replace'):
            elsewhere.append('  %s' % rel)

    if elsewhere:
        raise SystemExit('@napi-rs/keyring is used outside the wrapper, those '
                         'call sites would bypass the secret portal:\n'
                         + '\n'.join(elsewhere))
    print('password storage: still a single wrapper around @napi-rs/keyring.')


def regenerate_sources(tag):
    with tempfile.TemporaryDirectory() as work:
        src = Path(work) / 'src'
        run(['git', 'clone', '--quiet', '--depth', '1', '--branch', tag,
             'https://github.com/%s.git' % UPSTREAM, str(src)])
        check_password_storage(src)
        print('generating %s ...' % SOURCES)
        # --recursive: both package-lock.json (root & app/)
        # --electron-node-headers: headers for node-gyp
        run(['flatpak-node-generator', '--recursive', '--electron-node-headers',
             '--output', str(SOURCES.resolve()),
             'npm', str(src / 'package-lock.json')])


def write_manifest(tag, commit):
    """
    replace those two lines only, so the comments survive
    """
    text = MANIFEST.read_text(encoding='utf-8')
    text, n_tag = re.subn(r'(?m)^(\s*tag:\s*).*$', lambda m: m.group(1) + tag,
                          text, count=1)
    text, n_com = re.subn(r'(?m)^(\s*commit:\s*).*$', lambda m: m.group(1) + commit,
                          text, count=1)
    if n_tag != 1 or n_com != 1:
        raise SystemExit('manifest: tag/commit not uniquely identifiable')
    MANIFEST.write_text(text, encoding='utf-8')


def write_metainfo(version, notes, notes_url, today=None):
    """
    prepend a release entry. no-op if that version is already listed
    """
    tree = ET.parse(METAINFO)
    root = tree.getroot()
    releases = root.find('releases')
    if releases is None:
        releases = ET.SubElement(root, 'releases')
    if any(r.get('version') == version for r in releases.findall('release')):
        return False

    rel = ET.Element('release')
    rel.set('version', version)
    rel.set('date', (today or datetime.date.today()).isoformat())
    desc = ET.SubElement(rel, 'description')
    ET.SubElement(desc, 'p').text = notes.strip() or 'Upstream release %s.' % version
    if notes_url:
        url = ET.SubElement(rel, 'url')
        url.set('type', 'details')
        url.text = notes_url
    releases.insert(0, rel)
    ET.indent(tree, space='  ')
    tree.write(METAINFO, encoding='UTF-8', xml_declaration=True)
    with METAINFO.open('a', encoding='utf-8') as fh:
        fh.write('\n')
    return True


def emit_github_output(**values):
    path = os.environ.get('GITHUB_OUTPUT')
    if not path:
        return
    with open(path, 'a', encoding='utf-8') as fh:
        for key, value in values.items():
            if '\n' in str(value):
                fh.write('%s<<PUBLII_EOF\n%s\nPUBLII_EOF\n' % (key, value))
            else:
                fh.write('%s=%s\n' % (key, value))


def main():
    os.chdir(Path(__file__).resolve().parent)
    require_tools('git', 'flatpak-node-generator')

    cur_tag, cur_version = current_version()
    print('manifest is at:  %s (%s)' % (cur_version, cur_tag))

    version, build, notes, notes_url = latest_upstream()
    print('upstream says:   %s (build %s)' % (version, build))

    if version == cur_version:
        print('up to date, nothing changed.')
        return

    tag, commit = resolve_tag(version, build)
    print('tag:    %s' % tag)
    print('commit: %s' % commit)

    regenerate_sources(tag)
    write_manifest(tag, commit)
    write_metainfo(version, notes, notes_url)

    emit_github_output(version=version, tag=tag, changed='true')

    print()
    print('done: %s -> %s' % (cur_version, version))


if __name__ == '__main__':
    main()
