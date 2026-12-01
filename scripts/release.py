#!/usr/bin/env python3
"""Release Vitrin, keeping metadata.json, CHANGELOG.md, the git tag and the GitHub release in sync.

    scripts/release.py check                       metadata.json matches the newest version in CHANGELOG.md
    scripts/release.py VERSION --spices DIR        release VERSION and prepare the Spices branch in DIR

A release pulls translations from the Spices checkout, runs `make test`, moves the Unreleased notes
under the new version, updates metadata.json, commits, tags, pushes, publishes the GitHub release
(GITHUB_TOKEN must be set) and commits the spice on a new branch in the Spices checkout.
--dry-run does everything locally: no push, no GitHub release.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
METADATA = ROOT / 'src' / 'metadata.json'
CHANGELOG = ROOT / 'CHANGELOG.md'
REPO = 'martoney/vitrin'
UUID = 'vitrin'
UNRELEASED = '## Unreleased'


def semver(text):
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)', text)
    return tuple(map(int, match.groups())) if match else None


def newest_release(changelog):
    match = re.search(r'^## (\d+\.\d+\.\d+) - ', changelog, re.M)
    return match.group(1) if match else None


def unreleased_notes(changelog):
    match = re.search(rf'^{UNRELEASED}\n(.*?)(?=^## |\Z)', changelog, re.M | re.S)
    if not match:
        raise ValueError(f'CHANGELOG.md has no "{UNRELEASED}" section')
    return match.group(1).strip()


def cut_release(changelog, version, date):
    notes = unreleased_notes(changelog)
    if not notes:
        raise ValueError(f'the "{UNRELEASED}" section of CHANGELOG.md is empty')
    released = changelog.replace(f'{UNRELEASED}\n', f'{UNRELEASED}\n\n## {version} - {date}\n', 1)
    released = re.sub(rf'^## {re.escape(version)} - {date}\n\n+', f'## {version} - {date}\n\n', released, count=1, flags=re.M)
    return released, notes


def git(*args, cwd=ROOT):
    return subprocess.run(['git', *args], cwd=cwd, check=True, text=True, capture_output=True).stdout.strip()


def check():
    version = json.loads(METADATA.read_text())['version']
    newest = newest_release(CHANGELOG.read_text())
    if newest and newest != version:
        sys.exit(f'src/metadata.json says {version}, but the newest version in CHANGELOG.md is {newest}. Release with make release.')
    print(f'version {version} is in sync')


def publish(version, notes):
    request = urllib.request.Request(
        f'https://api.github.com/repos/{REPO}/releases', method='POST',
        data=json.dumps({'tag_name': f'v{version}', 'name': f'Vitrin {version}', 'body': notes}).encode(),
        headers={'Authorization': f'Bearer {os.environ["GITHUB_TOKEN"]}', 'Accept': 'application/vnd.github+json',
                 'X-GitHub-Api-Version': '2022-11-28'})
    with urllib.request.urlopen(request) as response:
        return json.load(response)['html_url']


def release(version, spices, dry_run, tests):
    metadata = json.loads(METADATA.read_text())
    if not semver(version):
        sys.exit(f'{version} is not a version like 1.2.3')
    if semver(version) <= semver(metadata['version']):
        sys.exit(f'{version} is not higher than the current {metadata["version"]}')
    if git('rev-parse', '--abbrev-ref', 'HEAD') != 'main' or git('status', '--porcelain'):
        sys.exit('release from a clean main branch')
    if git('tag', '--list', f'v{version}'):
        sys.exit(f'tag v{version} already exists')
    if not (spices / '.git').exists() or git('status', '--porcelain', cwd=spices):
        sys.exit(f'{spices} is not a clean cinnamon-spices-extensions checkout')
    if not dry_run and not os.environ.get('GITHUB_TOKEN'):
        sys.exit('set GITHUB_TOKEN to a token that can create releases in ' + REPO)
    date = datetime.date.today().isoformat()
    try:
        changelog, notes = cut_release(CHANGELOG.read_text(), version, date)
    except ValueError as e:
        sys.exit(str(e))

    for po in (spices / UUID / 'files' / UUID / 'po').glob('*.po'):
        ours = ROOT / 'src' / 'po' / po.name
        if not ours.exists() or ours.read_bytes() != po.read_bytes():
            shutil.copy(po, ours)
            print(f'translation from Spices: src/po/{po.name}')
    if tests:
        subprocess.run(['make', 'test'], cwd=ROOT, check=True)

    metadata['version'] = version
    METADATA.write_text(json.dumps(metadata, indent=4) + '\n')
    CHANGELOG.write_text(changelog)
    git('add', 'src/metadata.json', 'CHANGELOG.md', 'src/po')
    git('commit', '-q', '-m', f'Release {version}', '-m', notes)
    git('tag', '-a', f'v{version}', '-m', f'Vitrin {version}\n\n{notes}')
    print(f'committed and tagged v{version}')

    if dry_run:
        print('dry run: not pushing and not publishing the GitHub release')
    else:
        git('push', 'origin', 'main', f'v{version}')
        try:
            print(f'GitHub release: {publish(version, notes)}')
        except urllib.error.URLError as e:
            print(f'could not publish the GitHub release ({e}). The tag v{version} is pushed: create the release from it '
                  f'on GitHub with the notes of {version} in CHANGELOG.md.', file=sys.stderr)

    branch = f'{UUID}-{version}'
    git('checkout', '-q', '-b', branch, cwd=spices)
    subprocess.run(['make', '-s', 'spice', f'SPICES={spices}'], cwd=ROOT, check=True)
    git('add', UUID, cwd=spices)
    git('commit', '-q', '-m', f'{UUID}: Version {version}', '-m', notes, cwd=spices)
    print(f'Spices: committed "{UUID}: Version {version}" on branch {branch} in {spices}. Push it to your fork and open the pull request.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('version', help='"check", or the version to release, like 1.2.3')
    parser.add_argument('--spices', type=Path, help='a clean checkout of cinnamon-spices-extensions')
    parser.add_argument('--dry-run', action='store_true', help='no push and no GitHub release')
    parser.add_argument('--skip-tests', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.version == 'check':
        return check()
    if not args.spices:
        parser.error('--spices is required for a release')
    release(args.version, args.spices.resolve(), args.dry_run, not args.skip_tests)


if __name__ == '__main__':
    main()
