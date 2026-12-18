"""Manifest-path checks stable across Windows DOS/extended path spellings.

Validate only existing filesystem ancestors. Do not resolve a not-yet-created
leaf while another worker is creating its parents. True links/junctions
outside the permitted root are still rejected.
"""
import os
import re
from pathlib import Path,PureWindowsPath,PurePosixPath

def manifest_parts(name):
    text=os.fspath(name)
    if not isinstance(text,str) or not text or '\0' in text:raise ValueError('Empty/invalid manifest path.')
    windows=PureWindowsPath(text)
    if windows.anchor or PurePosixPath(text).is_absolute():raise ValueError('Manifest path must be relative: '+repr(text))
    parts=text.replace('\\','/').split('/')
    for part in parts:
        if part in ('','.','..') or part.endswith((' ','.')) or ':' in part or any(ord(c)<32 for c in part):raise ValueError('Invalid manifest path component: '+repr(text))
        if any(c in '<>"|?*' for c in part):raise ValueError('Invalid Windows filename character: '+repr(text))
        device=part.split('.')[0].upper()
        if device in {'CON','PRN','AUX','NUL','CONIN$','CONOUT$'} or re.fullmatch(r'(COM|LPT)[1-9¹²³]',device):raise ValueError('Reserved Windows device name in manifest: '+repr(text))
    return tuple(parts)

def windows_path_key(path):
    """Normalize equivalent DOS/extended-drive/UNC names for comparison only."""
    value=os.fspath(path).replace('/','\\')
    if value.lower().startswith('\\\\?\\unc\\'):value='\\\\'+value[8:]
    elif value.startswith('\\\\?\\') and re.match(r'^[A-Za-z]:\\',value[4:]):value=value[4:]
    if value.startswith('\\\\.\\'):raise ValueError('Device namespace is not a filesystem root.')
    result=PureWindowsPath(value)
    if not result.is_absolute() or '..' in result.parts:raise ValueError('Comparison requires a canonical absolute Windows path.')
    return result

def windows_contains(root,candidate):
    return windows_path_key(candidate).is_relative_to(windows_path_key(root))

def existing_ancestor(path):
    probe=Path(path)
    while True:
        try:
            # lstat also detects a dangling link: it must not be treated as a
            # harmless missing path and then followed by the file writer.
            probe.lstat()
            return probe
        except FileNotFoundError:
            parent=probe.parent
            if parent==probe:raise
            probe=parent

def same_tree_by_identity(root,ancestor):
    """Fallback for volume aliases whose spelling differs after resolution."""
    for candidate in [ancestor,*ancestor.parents]:
        try:
            if os.path.samefile(root,candidate):return True
        except (FileNotFoundError,NotADirectoryError):continue
    return False

def within(root,name):
    parts=manifest_parts(name)
    # Keep the caller's absolute root spelling in the returned Path, so later
    # relative_to(root) receipts remain portable. Resolve only for containment.
    base=Path(os.path.abspath(os.fspath(root)))
    if not base.is_dir():raise ValueError('Input/output root is not an existing directory: '+str(base))
    candidate=base.joinpath(*parts)
    ancestor=existing_ancestor(candidate)
    real_base=base.resolve(strict=True);real_ancestor=ancestor.resolve(strict=True)
    inside=windows_contains(real_base,real_ancestor) if os.name=='nt' else real_ancestor.is_relative_to(real_base)
    if not inside:inside=same_tree_by_identity(real_base,real_ancestor)
    if not inside:
        raise ValueError('Path resolves outside permitted root: '+repr(dict(root=str(base),name=os.fspath(name),
            candidate=str(candidate),existing_ancestor=str(ancestor),resolved_root=str(real_base),resolved_ancestor=str(real_ancestor))))
    return candidate

def prepare_copy_plan(source_root,dest_root,files):
    """Complete validation and directory creation BEFORE starting any copy jobs."""
    plan=[]
    for name,expected in files.items():
        source=within(source_root,name)
        if not source.is_file():raise FileNotFoundError('Missing source file: '+str(source))
        dest=within(dest_root,name);dest.parent.mkdir(parents=True,exist_ok=True)
        dest=within(dest_root,name)
        plan.append((source,dest,expected))
    return plan
