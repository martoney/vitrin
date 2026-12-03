#!/usr/bin/env python3
"""Build Vitrin's signed APT repository.

    scripts/apt.py OUT               the .deb files of every published GitHub release
    scripts/apt.py OUT --debs DIR    the .deb files in DIR

The repository is flat: OUT holds the packages, Packages, Release, InRelease, Release.gpg and the
public key vitrin.asc. The private key comes from APT_SIGNING_KEY (ASCII armor). Without any .deb
nothing is written. GITHUB_REPOSITORY picks the repository and GITHUB_TOKEN, if set, authenticates.
"""
import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path


def api(url):
    headers = {'Accept': 'application/vnd.github+json'}
    if os.environ.get('GITHUB_TOKEN'):
        headers['Authorization'] = f'Bearer {os.environ["GITHUB_TOKEN"]}'
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers)) as response:
        return json.load(response)


def release_debs(repo):
    releases = api(f'https://api.github.com/repos/{repo}/releases?per_page=100')
    return [asset['browser_download_url'] for release in releases if not release['draft'] and not release['prerelease']
            for asset in release['assets'] if asset['name'].endswith('.deb')]


def download(urls, into):
    for url in urls:
        with urllib.request.urlopen(url) as response, open(into / url.rsplit('/', 1)[1], 'wb') as file:
            shutil.copyfileobj(response, file)


def build(out, debs):
    out.mkdir(parents=True, exist_ok=True)
    for deb in debs:
        shutil.copy(deb, out)
    run = lambda *args, **kw: subprocess.run(args, cwd=out, check=True, **kw)
    packages = run('apt-ftparchive', 'packages', '.', capture_output=True).stdout
    (out / 'Packages').write_bytes(packages)
    (out / 'Packages.gz').write_bytes(gzip.compress(packages, mtime=0))
    release = run('apt-ftparchive', '-o', 'APT::FTPArchive::Release::Origin=Vitrin',
                  '-o', 'APT::FTPArchive::Release::Label=Vitrin', 'release', '.', capture_output=True).stdout
    (out / 'Release').write_bytes(release)
    with tempfile.TemporaryDirectory() as home:
        gpg = lambda *args, **kw: run('gpg', '--homedir', home, '--batch', '--yes', *args, **kw)
        gpg('--import', input=os.environ['APT_SIGNING_KEY'].encode(), capture_output=True)
        gpg('--armor', '--output', 'vitrin.asc', '--export')
        gpg('--clearsign', '--output', 'InRelease', 'Release')
        gpg('--armor', '--detach-sign', '--output', 'Release.gpg', 'Release')
        subprocess.run(['gpgconf', '--homedir', home, '--kill', 'all'], check=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('out', type=Path)
    parser.add_argument('--debs', type=Path, help='index these .deb files instead of the GitHub releases')
    args = parser.parse_args()
    if not os.environ.get('APT_SIGNING_KEY'):
        sys.exit('set APT_SIGNING_KEY to the ASCII-armored private signing key')
    with tempfile.TemporaryDirectory() as tmp:
        if args.debs:
            debs = sorted(args.debs.glob('*.deb'))
        else:
            download(release_debs(os.environ.get('GITHUB_REPOSITORY', 'martoney/vitrin')), Path(tmp))
            debs = sorted(Path(tmp).glob('*.deb'))
        if not debs:
            print('no .deb to publish')
            return
        build(args.out.resolve(), debs)
    print(f'APT repository with {len(debs)} package(s) in {args.out}')


if __name__ == '__main__':
    main()
