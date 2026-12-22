"""Disposable Actions client for reviewed public images; never edits operator auth."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def configure():
    if os.environ.get('GITHUB_ACTIONS') != 'true' or not os.environ.get('GITHUB_RUN_ID', '').isdigit():
        raise RuntimeError('Disposable GitHub Actions runner required')
    base = Path(os.environ['RUNNER_TEMP']).resolve()
    target = base / 'noc-reviewed-registry-client'
    target.mkdir(mode=0o700, exist_ok=False)
    original = Path(os.environ.get('DOCKER_CONFIG', str(Path.home() / '.docker'))) / 'config.json'
    config = {'auths': {}}
    if original.is_file():
        existing = json.loads(original.read_text())
        # Preserve configured egress and installed plugin locations, not stale
        # ambient credential helpers for public-image qualification.
        for key in ('proxies', 'cliPluginsExtraDirs'):
            if key in existing:
                config[key] = existing[key]
    (target / 'config.json').write_text(json.dumps(config))
    (target / 'config.json').chmod(0o600)
    env = dict(os.environ, DOCKER_CONFIG=str(target))
    user, token = env.get('NOC_DOCKERHUB_USER', ''), env.get('NOC_DOCKERHUB_TOKEN', '')
    if bool(user) != bool(token):
        raise RuntimeError('Both scoped DockerHub identity and token required')
    if token:
        result = subprocess.run(['/usr/bin/docker', 'login', '--username', user, '--password-stdin', 'docker.io'],
                                input=token.encode(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=env, timeout=60)
        if result.returncode:
            raise RuntimeError('Explicit DockerHub authentication failed; no anonymous fallback')
    # Installed system plugins remain discoverable. Only this disposable job's
    # commands get bounded download retries. No operator configuration is changed.
    wrapper = target / 'bin'
    wrapper.mkdir(mode=0o700)
    (wrapper / 'docker').write_text('#!/bin/sh\nexec /usr/bin/python3 "' + str(Path(__file__).resolve()) + '" --docker "$@"\n')
    (wrapper / 'docker').chmod(0o700)
    with open(os.environ['GITHUB_ENV'], 'a') as output:
        output.write('DOCKER_CONFIG=' + str(target) + '\n')
    with open(os.environ['GITHUB_PATH'], 'a') as output:
        output.write(str(wrapper) + '\n')
    print('Public-image client isolated; authentication=' + ('explicit scoped identity' if token else 'anonymous public access'))


def docker(arguments):
    download = bool(arguments) and (arguments[0] in ('pull', 'build') or arguments[:2] in (['compose', 'build'], ['compose', 'pull']))
    if not download:
        os.execv('/usr/bin/docker', ['docker', *arguments])
    for attempt in range(3):
        # Stream output without retaining credentials or private build content.
        process = subprocess.Popen(['/usr/bin/docker', *arguments], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        transient = False
        rejected = False
        for raw in process.stdout:
            sys.stdout.buffer.write(raw)
            sys.stdout.buffer.flush()
            line = raw.decode(errors='replace').lower()
            transient |= any(x in line for x in ('toomanyrequests', '429 too many', '503 service unavailable', '502 bad gateway', 'connection reset by peer', 'i/o timeout'))
            rejected |= any(x in line for x in ('401 unauthorized', 'incorrect username or password', 'certificate signed by unknown', 'digest mismatch'))
        status = process.wait()
        if status == 0 or rejected or not transient or attempt == 2:
            return status
        delay = (15, 30)[attempt]
        print(f'[registry] Transient download failure; bounded retry in {delay}s', flush=True)
        time.sleep(delay)
    raise AssertionError('Unreachable')


if __name__ == '__main__':
    if sys.argv[1:] == ['--configure']:
        configure()
    elif sys.argv[1:2] == ['--docker']:
        raise SystemExit(docker(sys.argv[2:]))
    else:
        raise SystemExit('Expected --configure or --docker')
