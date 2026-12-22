#!/usr/bin/env python3
"""Offline materializer/validator for portable role capability payloads.

This is source packaging, not a runtime installer. Normal Hermes profile
installation remains the only installation path; no downloads/auth/subprocesses.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
NARROW = {'hermes-wear', 'agency-orchestrator', 'academy-dean', 'council-steward'}
GUIDE = 'skills/capabilities/profile-capabilities'
SHA = re.compile(r'^[0-9a-f]{40}$')
SHA256 = re.compile(r'^[0-9a-f]{64}$')
EXCLUDED_PARTS = {'__pycache__', '.pytest_cache'}


def load_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def json_text(value) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + '\n'


def bytes_hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def file_hash(path: Path) -> str:
    return bytes_hash(path.read_bytes())


def _is_packageable_file(path: Path, rel: Path, *, exclude_tests: bool = False) -> bool:
    if not path.is_file() or path.is_symlink():
        return False
    if any(part in EXCLUDED_PARTS for part in rel.parts) or path.suffix == '.pyc':
        return False
    if exclude_tests and rel.parts and rel.parts[0] == 'tests':
        return False
    return True


def _is_safe_rel_path(value: str) -> bool:
    if not isinstance(value, str) or not value:
        return False
    p = Path(value)
    return not p.is_absolute() and '..' not in p.parts


def load_personalities(root: Path, expected: dict[str, str]) -> dict[str, dict[str, str]]:
    """Curated author-owned personality sources, not files copied into Hermes homes."""
    folder = root / 'personalities'
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError('missing or invalid personalities source directory')
    result = {}
    fields = {'description', 'system_prompt', 'tone', 'style'}
    for source in sorted(folder.iterdir()):
        if (not source.is_file() or source.is_symlink()
                or source.suffix != '.json' or source.stem not in expected):
            raise ValueError('unknown or unsafe personality source: ' + source.name)
        value = load_json(source)
        if not isinstance(value, dict) or set(value) != fields:
            raise ValueError('invalid personality fields: ' + source.name)
        if (any(not isinstance(value[field], str) or not value[field].strip()
                for field in fields)
                or len(value['system_prompt']) < 180
                or len(value['system_prompt']) > 3000
                or any(len(value[field]) > 180 for field in ('description', 'tone', 'style'))):
            raise ValueError('invalid personality content: ' + source.name)
        result[source.stem] = value
    return result


def source_profiles(root: Path) -> dict[str, str]:
    result = {}
    for pack in load_json(root / 'packs.json')['packs']:
        for row in load_json(root / pack['manifest'])['profiles']:
            if row['name'] in result:
                raise ValueError('duplicate roster identity: ' + row['name'])
            result[row['name']] = str(Path(pack['path']) / 'profiles' / row['name'])
    result['hermes-wear'] = 'hermes-wear'
    return result


def _validate_integrations(integrations: dict) -> None:
    """Validate all reviewed plugin and MCP templates once up front."""
    expected_entrypoints = {
        'pixelorama': '<pixelorama-mcp-checkout>/mcp-server/dist/index.js',
        'aseprite': '<aseprite-mcp-checkout>/build/index.js',
        'godot': '<godot-mcp-checkout>/build/index.js',
    }
    for name, item in integrations.get('plugins', {}).items():
        if not SHA.fullmatch(item.get('commit', '')):
            raise ValueError('plugin requires immutable pin: ' + item.get('name', name))
    for name, item in integrations.get('mcps', {}).items():
        cfg = item['config']
        if cfg.get('enabled') is not False or cfg.get('sampling', {}).get('enabled') is not False:
            raise ValueError('integration auto-activation/sampling: ' + item.get('name', name))
        if item.get('transport') == 'local-stdio':
            entrypoint = expected_entrypoints.get(item['name'])
            tools = cfg.get('tools', {})
            allowlist = tools.get('include')
            if (not entrypoint or not SHA.fullmatch(item.get('commit', ''))
                    or cfg.get('command') != 'node' or cfg.get('args') != [entrypoint]
                    or 'url' in cfg or cfg.get('env') or cfg.get('cwd')
                    or cfg.get('trust') != 'untrusted'
                    or cfg.get('elicitation', {}).get('enabled') is not False
                    or cfg.get('supports_parallel_tool_calls') is not False
                    or tools.get('resources') is not False or tools.get('prompts') is not False
                    or not isinstance(allowlist, list) or not allowlist
                    or any(not isinstance(tool, str) or not re.fullmatch(r'[a-z][a-z0-9_]*', tool)
                           for tool in allowlist)
                    or set(allowlist).intersection(item['required_tool_exclusions'])):
                raise ValueError('invalid reviewed local MCP template: ' + item['name'])
        else:
            if not str(cfg.get('url', '')).startswith('https://') or 'command' in cfg:
                raise ValueError('invalid reviewed HTTPS MCP template: ' + item['name'])
            if 'catalog_commit' in item and not SHA.fullmatch(str(item['catalog_commit'])):
                raise ValueError('invalid HTTPS MCP catalog_commit: ' + item['name'])
            if 'manifest_sha256' in item and not SHA256.fullmatch(str(item['manifest_sha256'])):
                raise ValueError('invalid HTTPS MCP manifest_sha256: ' + item['name'])
        if cfg.get('headers') or cfg.get('env'):
            raise ValueError('credential-bearing MCP seed: ' + item['name'])


def render_outputs(root: Path, data: dict) -> dict[Path, bytes]:
    """Validate exact selections before rendering ANY output (fail closed)."""
    records = data['profiles']
    names = [r['profile'] for r in records]
    expected = source_profiles(root)
    if len(names) != len(set(names)) or set(names) != set(expected):
        raise ValueError('capability identities do not exactly match public source rosters + Wear')
    personalities = load_personalities(root, expected)
    if set(personalities) != set(expected):
        raise ValueError('all public distributions require a curated native personality')
    if len({p['description'] for p in personalities.values()}) != len(personalities):
        raise ValueError('personality descriptions must be individually distinctive')
    expected_seed_names = {'agency-orchestrator', 'hermes-wear'}
    preserved_config_seeds = load_json(root / 'capabilities/preserved-config-seeds.json')
    if set(preserved_config_seeds) != expected_seed_names or any(
        not isinstance(value, dict) or 'display' in value or
        'personalities' in (value.get('agent') or {})
        for value in preserved_config_seeds.values()
    ):
        raise ValueError('invalid explicitly preserved native config seeds')
    lock = load_json(root / 'capabilities/skills.lock.json')['skills']
    integrations = load_json(root / 'capabilities/integrations.json')
    _validate_integrations(integrations)

    # Read and hash canonical skill trees once, reusing cached bytes across profiles.
    skill_bytes_cache: dict[str, dict[str, bytes]] = {}
    for name, record in lock.items():
        if not SHA.fullmatch(record['commit']):
            raise ValueError('unresolved skill pin: ' + name)
        if not _is_safe_rel_path(record.get('install_path', '')):
            raise ValueError('unsafe skill install_path: ' + name)
        tree = root / 'capabilities/skills' / name
        actual_hashes: dict[str, str] = {}
        cached_files: dict[str, bytes] = {}
        for p in sorted(tree.rglob('*')):
            if p.is_symlink():
                raise ValueError('symlink in canonical skill tree: ' + name)
            rel = p.relative_to(tree)
            if not _is_packageable_file(p, rel, exclude_tests=True):
                continue
            raw = p.read_bytes()
            rel_posix = rel.as_posix()
            cached_files[rel_posix] = raw
            actual_hashes[rel_posix] = bytes_hash(raw)
        if actual_hashes != record['files'] or not (tree / 'LICENSE').is_file():
            raise ValueError('canonical skill hash/license drift: ' + name)
        skill_bytes_cache[name] = cached_files

    outputs: dict[Path, bytes] = {}
    table = ['# Complete capability matrix', '',
             'Every public profile is included. Supplemental skills are shipped on demand; all external integrations are disabled opt-ins. Existing role-owned jobs remain unchanged.', '',
             '| Profile | Supplemental skills | Optional plugins | Optional MCPs |',
             '|---|---|---|---|']
    csv_buffer = io.StringIO(newline='')
    writer = csv.writer(csv_buffer, lineterminator='\n')
    writer.writerow(['profile', 'pack', 'skills', 'plugins', 'mcps', 'decision'])

    for row in records:
        name = row['profile']
        if row['path'] != expected[name]:
            raise ValueError('profile source path drift: ' + name)
        target = root / row['path']
        actual_owned = sorted(p.parent.name for p in (target / 'skills').glob('*/SKILL.md'))
        if actual_owned != row['existing_skills']:
            raise ValueError('role-owned skill drift: ' + name)
        if (target / '.no-bundled-skills').exists() != row['bundled_skills_opt_out']:
            raise ValueError('bundled skill opt-out drift: ' + name)
        if name in NARROW and any(row[k] for k in ('skills', 'plugins', 'mcps')):
            raise ValueError('narrow profile execution expansion: ' + name)
        for kind in ('skills', 'plugins', 'mcps'):
            ids = [i['name'] for i in row[kind]]
            if len(ids) != len(set(ids)):
                raise ValueError('duplicate selection: ' + name + '/' + kind)
        for selected in row['skills']:
            skill = selected['name']
            if skill not in lock or skill in row['existing_skills']:
                raise ValueError('unreviewed or duplicate skill: ' + name + '/' + skill)
            destination = Path(lock[skill]['install_path'])
            cached_files = skill_bytes_cache[skill]
            for rel, raw in cached_files.items():
                outputs[target / destination / rel] = raw
        for shadow in row.get('seed_shadows', []):
            if shadow['name'] not in row['existing_skills']:
                raise ValueError('seeding shadow must preserve a role-owned skill: ' + name)
            if not _is_safe_rel_path(shadow.get('source', '')) or not _is_safe_rel_path(shadow.get('destination', '')):
                raise ValueError('unsafe seeding shadow path: ' + name)
            source = target / shadow['source']
            destination = target / shadow['destination']
            if not source.is_dir() or source.is_symlink():
                raise ValueError('missing or unsafe seeding shadow source: ' + name)
            if not shadow['destination'].startswith('skills/') or source == destination:
                raise ValueError('invalid seeding shadow destination: ' + name)
            for item in source.rglob('*'):
                if item.is_symlink():
                    raise ValueError('symlink in seeding shadow source: ' + name)
                rel = item.relative_to(source)
                if _is_packageable_file(item, rel):
                    outputs[destination / rel] = item.read_bytes()
        catalog = {'profile': name, 'role': row['role'], 'reason': row['reason'],
                   'skills': row['skills'], 'plugins': [], 'mcps': [],
                   'seed_shadows': row.get('seed_shadows', [])}
        guide = target / GUIDE
        if 'local_tools' in row:
            selected_tools = row['local_tools']
            if not selected_tools or len(selected_tools) != len(set(selected_tools)):
                raise ValueError('invalid local tools selection: ' + name)
            catalog['local_tools'] = []
            for tool in selected_tools:
                if tool not in integrations.get('local_tools', {}):
                    raise ValueError('unreviewed local tool: ' + tool)
                catalog['local_tools'].append({'name': tool, **integrations['local_tools'][tool]})
        for kind in ('plugins', 'mcps'):
            for selected in row[kind]:
                item = integrations[kind].get(selected['name'])
                if item is None:
                    raise ValueError('unreviewed integration: ' + selected['name'])
                item = {**item, 'reason': selected['reason']}
                if kind == 'plugins':
                    item['install_command'] = ['hermes', '-p', name, 'plugins', 'install', item['identifier'],
                                               '--ref', item['commit'], '--no-enable', '--no-deps']
                else:
                    cfg = item['config']
                    if 'tools' in selected:
                        selected_tools = selected['tools']
                        approved = cfg.get('tools', {}).get('include', [])
                        if (item.get('transport') != 'local-stdio' or not selected_tools
                                or len(selected_tools) != len(set(selected_tools))
                                or not set(selected_tools) <= set(approved)):
                            raise ValueError('invalid per-profile MCP tools: ' + name + '/' + item['name'])
                        item['config'] = {**cfg, 'tools': {**cfg['tools'], 'include': selected_tools}}
                    if item.get('transport') == 'local-stdio':
                        if item['name'] == 'godot':
                            patch = root / 'capabilities/mcps/godot-local.patch'
                            item['setup_patch'] = 'references/godot-local.patch'
                            outputs[guide / item['setup_patch']] = patch.read_bytes()
                            outputs[guide / 'references/godot-setup.md'] = (
                                root / 'capabilities/mcps/godot-setup.md').read_bytes()
                        else:
                            patch = target / item['setup_patch']
                        if not patch.is_file() or file_hash(patch) != item['setup_patch_sha256']:
                            raise ValueError('invalid reviewed local MCP template: ' + item['name'])
                catalog[kind].append(item)
        outputs[guide / 'references/catalog.json'] = json_text(catalog).encode()
        # These two role-specific seeds preserve existing native execution
        # restrictions (notably Wear's disabled execution toolsets). Never
        # replace them with personality-only config.
        config_seed = copy.deepcopy(preserved_config_seeds[name]) if name in preserved_config_seeds else {}
        if row['mcps']:
            seed = {'mcp_servers': {m['name']: m['config'] for m in catalog['mcps']}}
            outputs[guide / 'references/mcp-servers.json'] = json_text(seed).encode()
            if row.get('config_seed', False):
                config_seed['mcp_servers'] = seed['mcp_servers']
        personality = personalities.get(name)
        if config_seed or personality:
            # Native Hermes accepts JSON as YAML; never discard a reviewed MCP seed
            # when adding a persona. This affects fresh installs only; Hermes
            # preserves recipients' customized config.yaml on ordinary updates.
            config = dict(config_seed)
            if personality:
                agent = dict(config.get('agent') or {})
                agent['personalities'] = {name: personality}
                config['agent'] = agent
                display = dict(config.get('display') or {})
                display['personality'] = name
                config['display'] = display
            outputs[target / 'config.yaml'] = json_text(config).encode()
        if row['plugins']:
            pack = {'name': name + '-integrations', 'version': '1.0.0',
                    'description': 'Optional reviewed integrations; never installed automatically.',
                    'plugins': [{'repo': p['repository'], 'subdir': p['subdir'], 'ref': p['commit']} for p in catalog['plugins']]}
            outputs[guide / 'references/hermes-pack.yaml'] = json_text(pack).encode()
        skill_list = '\n'.join('- `' + s['name'] + '`: ' + s['reason'] for s in row['skills']) or '- No additional execution skill: existing specialist workflows already cover this scope.'
        local_tools = ''
        if row.get('local_tools'):
            tools_list = ', '.join('`' + tool + '`' for tool in row['local_tools'])
            local_tools = ('\n## Local tools\n\n'
                           f'{tools_list}. The catalog lists prerequisites, usage and upstream documentation. '
                           'Use only tools already available in the authorized workspace.\n')
        if any(m['name'] == 'godot' for m in catalog['mcps']):
            local_tools += ('\nFor the local Godot MCP, read `references/godot-setup.md` and its matching '
                            'catalog entry. Use a disposable project checkout for interactive testing.\n')
        skill = f'''---
name: profile-capabilities
description: "Use when discovering this profile's skills or optional integrations."
version: 1.0.0
author: Hermes Profile Packs contributors
license: AGPL-3.0-only
---

# Capabilities for {name}

{row['role']}

## Role-specific selection

{row['reason']}

{skill_list}
{local_tools}
## Procedure

1. Prefer the existing role-owned workflow and native Hermes tools. Load one matching supplemental skill on demand with `skill_view`; never preload the whole catalog or duplicate a capability via a connector and MCP.
2. Read `references/catalog.json` with `skill_view(name="profile-capabilities", file_path="references/catalog.json")` for exact optional integration pins, prerequisites, privacy/egress disclosures, setup and fallback decisions. A listed integration is not an installed or authenticated integration.
3. All external plugins/MCPs are explicit opt-ins. Do not connect, download, launch, authenticate, schedule, upload records/code, or change live configuration merely because a profile was installed. Even anonymous hosted services disclose queries. Native read/search/file/browser tools remain the fallback when available and authorized.
4. If the user chooses an integration, inspect current `hermes` CLI help, exact profile identity, existing connectors and enabled state. Obtain consent for the named service, transmitted data, costs and permissions. Use supported Hermes UI/CLI; never edit live YAML, bypass TLS, ask for secrets in chat, or copy credentials between profiles.
5. Plugin commands in the catalog stage reviewed code disabled without dependency installation. Review current capability and dependency consent before a separate enable action. Warning: native `plugins pack install` enables plugins; `references/hermes-pack.yaml`, if present, is an explicit activation recipe, NOT disabled staging. Use the individual `--no-enable --no-deps` catalog commands for staging, and never invoke pack install during profile provisioning.
6. Fresh installs may contain disabled MCP config seeds. Existing-profile updates preserve user config: compare `references/mcp-servers.json` when present and use supported MCP setup only after approval. Do not reset the whole config or overwrite existing accounts. MCP sampling is disabled; pruning/allowlisting tools and provider authentication are separate decisions.
7. Read back exact enabled state and tools after any approved change. Test a non-sensitive read. Report credential/setup/network failures honestly; do not pretend a failed lookup returned no data. Account for reload/new-session effects; never restart a gateway implicitly.
8. Preserve user customizations. Native distribution updates replace shipped skill roots, but unrelated skill roots survive. Review same-name local collisions before updating; do not claim user-edited shipped skills are protected. Rollback is a reviewed source revision plus a separate approved installed-state restore, never deleting all skills or secrets.

## Boundaries

Installing this pack does not widen role authority or tool permissions. Council retains minimum-necessary personal context and professional-advice boundaries. Academy retains teaching, assessment and CE routing contracts. Coordination profiles remain coordination-only. Wear must keep wrist-first output, device capability verification, backend approvals, and its disabled execution toolsets; unavailable device tools mean no action, not invented success.
'''
        outputs[guide / 'SKILL.md'] = skill.encode()
        values = [name, ', '.join(s['name'] for s in row['skills']) or 'retain only',
                  ', '.join(s['name'] for s in row['plugins']) or 'none',
                  ', '.join(s['name'] for s in row['mcps']) or 'none']
        table.append('| ' + ' | '.join(values) + ' |')
        writer.writerow([name, row['pack'], values[1], values[2], values[3], row['reason']])
    outputs[root / 'docs/CAPABILITY_MATRIX.md'] = ('\n'.join(table) + '\n').encode()
    outputs[root / 'capabilities/matrix.csv'] = csv_buffer.getvalue().encode()
    return outputs


def _validate_skill_indexes(root: Path, profiles: list[dict]) -> list[str]:
    errors = []
    for row in profiles:
        for index in (root / row['path'] / 'skills').rglob('SKILL.md'):
            text = index.read_text(encoding='utf-8')
            parts = text.split('---', 2) if text.startswith('---') else []
            header = parts[1] if len(parts) == 3 else ''
            match = re.search(r'^name:\s*["\']?([a-z0-9-]+)["\']?\s*$', header, re.M)
            if index.is_symlink() or not match or match[1] != index.parent.name:
                errors.append('skill identity/symlink violation: ' + str(index.relative_to(root)))
    return errors


def _prune_empty_dirs(base: Path) -> None:
    if not base.is_dir():
        return
    for d in sorted((p for p in base.rglob('*') if p.is_dir()), key=lambda p: len(p.parts), reverse=True):
        try:
            d.rmdir()
        except OSError:
            pass
    try:
        base.rmdir()
    except OSError:
        pass


def run(root: Path = ROOT, *, check: bool = True, data: dict | None = None) -> list[str]:
    if data is None:
        data = load_json(root / 'capabilities/profiles.json')
    outputs = render_outputs(root, data)
    errors = []
    baseline = load_json(root / 'capabilities/baseline.json')['profile_source_files']
    for row in data['profiles']:
        soul_rel = (Path(row['path']) / 'SOUL.md').as_posix()
        if soul_rel not in baseline:
            errors.append('profile missing baseline protection: ' + soul_rel)
    for relative, digest in baseline.items():
        path = root / relative
        if not path.is_file() or file_hash(path) != digest:
            errors.append('original profile functionality changed: ' + relative)
    if check:
        errors.extend(_validate_skill_indexes(root, data['profiles']))
    if errors:
        return errors  # Never regenerate over drift in original authored source.

    for path, content in outputs.items():
        if check:
            if not path.is_file() or path.read_bytes() != content:
                errors.append('missing/stale generated artifact: ' + str(path.relative_to(root)))
        else:
            if not path.is_file() or path.read_bytes() != content:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)

    output_keys = outputs.keys()
    for row in data['profiles']:
        bases = [p for p in (root / row['path'] / 'skills').iterdir()
                 if p.is_dir() and p.name not in row['existing_skills']]
        actual = {p for base in bases for p in base.rglob('*')
                  if _is_packageable_file(p, p.relative_to(base))}
        extra = actual - output_keys
        if check:
            errors.extend('unexpected supplemental file: ' + str(p.relative_to(root)) for p in sorted(extra))
        else:
            for p in sorted(extra):
                p.unlink()
            for base in bases:
                _prune_empty_dirs(base)

    if not check:
        errors.extend(_validate_skill_indexes(root, data['profiles']))
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='read-only drift and safety validation (default)')
    parser.add_argument('--write', action='store_true', help='materialize source artifacts offline; never touches installed profiles')
    args = parser.parse_args()
    if args.check and args.write:
        parser.error('choose --check or --write')
    try:
        full_data = load_json(ROOT / 'capabilities/profiles.json')
        errors = run(check=not args.write, data=full_data)
    except (ValueError, KeyError, OSError) as exc:
        print('Capability validation failed: ' + str(exc), file=sys.stderr)
        return 1
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        return 1
    profiles = full_data['profiles']
    print(json_text({'status': 'PASS', 'profiles': len(profiles), 'by_pack': dict(Counter(r['pack'] for r in profiles)),
                     'supplemental_skill_assignments': sum(len(r['skills']) for r in profiles),
                     'plugin_opt_ins': sum(len(r['plugins']) for r in profiles),
                     'mcp_opt_ins': sum(len(r['mcps']) for r in profiles)}), end='')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
