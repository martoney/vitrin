#!/usr/bin/env python3
"""Submit Vitrin to Cinnamon Spices, and release it once Spices has merged it.

    scripts/release.py check                          metadata.json matches the newest version in CHANGELOG.md
    scripts/release.py submit VERSION --spices DIR    commit the spice as VERSION on the Spices pull request branch
    scripts/release.py release VERSION --spices DIR   after Spices merged VERSION: bump, tag, push, publish, package

submit pulls translations from the Spices checkout, runs `make test`, and commits the spice, with
VERSION in its metadata.json and the Unreleased notes, on the branch vitrin-VERSION (or --branch).
Run it again to add review changes to the same branch. It changes nothing in this repository
except translations.

release refuses unless the vitrin folder merged in the Spices repository is exactly the spice
built from this checkout as VERSION. It then moves the Unreleased notes under the version, updates
metadata.json, commits, tags, builds the .deb, pushes, publishes the GitHub release with the .deb
attached, and runs the Pages workflow, which adds the .deb to the APT repository (GITHUB_TOKEN must
be set). --dry-run skips the push, the GitHub release and the APT repository.
"""
import argparse
import datetime
import filecmp
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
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


def github(url, data, content_type='application/json'):
    request = urllib.request.Request(url, method='POST', data=data, headers={
        'Authorization': f'Bearer {os.environ["GITHUB_TOKEN"]}', 'Accept': 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28', 'Content-Type': content_type})
    with urllib.request.urlopen(request) as response:
        body = response.read()
        return json.loads(body) if body else None


def publish(version, notes, deb):
    release = github(f'https://api.github.com/repos/{REPO}/releases',
                     json.dumps({'tag_name': f'v{version}', 'name': f'Vitrin {version}', 'body': notes}).encode())
    github(release['upload_url'].split('{')[0] + f'?name={deb.name}', deb.read_bytes(), 'application/vnd.debian.binary-package')
    github(f'https://api.github.com/repos/{REPO}/actions/workflows/pages.yml/dispatches', json.dumps({'ref': 'main'}).encode())
    return release['html_url']


def build_deb(into):
    return Path(subprocess.run([ROOT / 'scripts' / 'deb.sh', into], check=True, capture_output=True, text=True).stdout.strip())


def write_version(path, version):
    metadata = json.loads(path.read_text())
    metadata['version'] = version
    path.write_text(json.dumps(metadata, indent=4) + '\n')


def require_release_state(version):
    current = json.loads(METADATA.read_text())['version']
    if not semver(version):
        sys.exit(f'{version} is not a version like 1.2.3')
    if semver(version) <= semver(current):
        sys.exit(f'{version} is not higher than the current {current}')
    if git('rev-parse', '--abbrev-ref', 'HEAD') != 'main' or git('status', '--porcelain'):
        sys.exit('run this from a clean main branch')
    try:
        notes = unreleased_notes(CHANGELOG.read_text())
    except ValueError as e:
        sys.exit(str(e))
    if not notes:
        sys.exit(f'the "{UNRELEASED}" section of CHANGELOG.md is empty')
    return notes


def require_clean_spices(spices):
    if not (spices / '.git').exists() or git('status', '--porcelain', cwd=spices):
        sys.exit(f'{spices} is not a clean cinnamon-spices-extensions checkout')


def spices_remote(spices):
    return 'upstream' if 'upstream' in git('remote', cwd=spices).split() else 'origin'


def pull_translations(po_dir):
    pulled = []
    for po in sorted(po_dir.glob('*.po')):
        ours = ROOT / 'src' / 'po' / po.name
        if not ours.exists() or ours.read_bytes() != po.read_bytes():
            shutil.copy(po, ours)
            pulled.append(po.name)
            print(f'translation from Spices: src/po/{po.name}')
    return pulled


def build_spice(into, version):
    subprocess.run(['make', '-s', 'spice', f'SPICES={into}'], cwd=ROOT, check=True)
    write_version(into / UUID / 'files' / UUID / 'metadata.json', version)


def differences(merged, built, prefix=''):
    compared = filecmp.dircmp(merged, built)
    found = [f'only in Spices: {prefix}{name}' for name in compared.left_only]
    found += [f'only here: {prefix}{name}' for name in compared.right_only]
    found += [f'differs: {prefix}{name}' for name in compared.diff_files + compared.funny_files]
    for name in compared.common_dirs:
        found += differences(Path(merged) / name, Path(built) / name, f'{prefix}{name}/')
    return [line for line in found if not re.search(r'files/[^/]+/po/[^/]+\.po$', line)]


def submit(version, spices, branch, tests):
    notes = require_release_state(version)
    require_clean_spices(spices)
    if pull_translations(spices / UUID / 'files' / UUID / 'po'):
        git('add', 'src/po')
        git('commit', '-q', '-m', 'Update translations from Spices')
    if tests:
        subprocess.run(['make', 'test'], cwd=ROOT, check=True)

    branch = branch or f'{UUID}-{version}'
    existing = bool(git('branch', '--list', branch, cwd=spices))
    if existing:
        git('checkout', '-q', branch, cwd=spices)
    else:
        remote = spices_remote(spices)
        git('fetch', '-q', remote, 'master', cwd=spices)
        git('checkout', '-q', '-b', branch, f'{remote}/master', cwd=spices)
    build_spice(spices, version)
    git('add', UUID, cwd=spices)
    if not git('status', '--porcelain', cwd=spices):
        print(f'Spices: {branch} already holds this version of the spice; nothing to commit.')
        return
    title = f'{UUID}: Version {version}' + (', review changes' if existing else '')
    git('commit', '-q', '-m', title, '-m', notes, cwd=spices)
    print(f'Spices: committed "{title}" on {branch} in {spices}. Push it with: git -C {spices} push -u origin {branch}')


def release(version, spices, dry_run, tests):
    notes = require_release_state(version)
    require_clean_spices(spices)
    if git('tag', '--list', f'v{version}'):
        sys.exit(f'tag v{version} already exists')
    if not dry_run and not os.environ.get('GITHUB_TOKEN'):
        sys.exit('set GITHUB_TOKEN to a token that can create releases in ' + REPO)
    remote = spices_remote(spices)
    git('fetch', '-q', remote, 'master', cwd=spices)

    with tempfile.TemporaryDirectory() as tmp:
        merged, built = Path(tmp) / 'merged', Path(tmp) / 'built'
        merged.mkdir()
        archive = subprocess.run(['git', 'archive', f'{remote}/master', UUID], cwd=spices, capture_output=True)
        if archive.returncode:
            sys.exit(f'{UUID} is not in {remote}/master yet. Release once Spices has merged it.')
        subprocess.run(['tar', '-x', '-C', merged], input=archive.stdout, check=True)
        build_spice(built, version)
        found = differences(merged / UUID, built / UUID)
        if found:
            sys.exit(f'the {UUID} merged in {remote}/master is not this checkout as {version}:\n  ' + '\n  '.join(found))
        pull_translations(merged / UUID / 'files' / UUID / 'po')

    if tests:
        subprocess.run(['make', 'test'], cwd=ROOT, check=True)
    changelog, _ = cut_release(CHANGELOG.read_text(), version, datetime.date.today().isoformat())
    write_version(METADATA, version)
    CHANGELOG.write_text(changelog)
    git('add', 'src/metadata.json', 'CHANGELOG.md', 'src/po')
    git('commit', '-q', '-m', f'Release {version}', '-m', notes)
    git('tag', '-a', f'v{version}', '-m', f'Vitrin {version}\n\n{notes}')
    print(f'committed and tagged v{version}')
    deb = build_deb(ROOT / 'build')
    print(f'package: {deb}')
    if dry_run:
        print('dry run: not pushing, not publishing the GitHub release and not updating the APT repository')
        return
    git('push', 'origin', 'main', f'v{version}')
    try:
        print(f'GitHub release: {publish(version, notes, deb)}')
        print('APT repository: the Pages workflow is updating it')
    except urllib.error.URLError as e:
        print(f'could not finish the GitHub release ({e}). The tag v{version} is pushed. On GitHub, create the release from it '
              f'with the notes of {version} in CHANGELOG.md, attach {deb}, and run the Pages workflow.', file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('action', choices=['check', 'submit', 'release'])
    parser.add_argument('version', nargs='?', help='the version, like 1.2.3')
    parser.add_argument('--spices', type=Path, help='a clean checkout of your fork of cinnamon-spices-extensions')
    parser.add_argument('--branch', help='submit: the pull request branch (default vitrin-VERSION)')
    parser.add_argument('--dry-run', action='store_true', help='release: no push and no GitHub release')
    parser.add_argument('--skip-tests', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.action == 'check':
        return check()
    if not args.version or not args.spices:
        parser.error(f'{args.action} needs a version and --spices')
    if args.action == 'submit':
        submit(args.version, args.spices.resolve(), args.branch, not args.skip_tests)
    else:
        release(args.version, args.spices.resolve(), args.dry_run, not args.skip_tests)


if __name__ == '__main__':
    main()
