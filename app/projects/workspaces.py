from __future__ import annotations
import os, shutil, uuid, zipfile, io
from pathlib import Path, PurePosixPath
from fastapi import HTTPException, UploadFile
IGNORED={".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "dist", "build", ".next"}
BLOCKED={".env", ".env.local", ".env.production", ".env.development", "id_rsa", "id_ed25519"}
MAX_ARCHIVE=50*1024*1024; MAX_EXPANDED=250*1024*1024; MAX_FILES=5000
def workspace_root():
    p=Path(os.getenv("DEVPILOT_WORKSPACE_ROOT", "./managed_workspaces")).expanduser().resolve(); p.mkdir(parents=True, exist_ok=True); return p
def project_workspace(user_id: str, workspace_key: str) -> Path:
    try: user=str(uuid.UUID(user_id)); key=str(uuid.UUID(workspace_key))
    except (ValueError, TypeError, AttributeError) as e: raise HTTPException(400, "Invalid workspace identity.") from e
    root=workspace_root(); target=(root/user/key).resolve()
    if not target.is_relative_to(root): raise HTTPException(400, "Invalid workspace location.")
    return target
def safe_member(name: str):
    if not name or "\\" in name or name.startswith(("/", "\\")): raise ValueError("Archive contains an unsafe path.")
    p=PurePosixPath(name)
    if p.is_absolute() or any(x in {"", ".", ".."} for x in p.parts): raise ValueError("Archive contains path traversal.")
    if any(x.lower() in IGNORED or x.lower() in BLOCKED for x in p.parts): raise ValueError("Archive contains a blocked directory or sensitive file.")
    if p.parts and p.parts[0].endswith(":"): raise ValueError("Archive contains a drive-qualified path.")
    return p
async def extract_project_zip(upload: UploadFile, destination: Path):
    data=await upload.read(MAX_ARCHIVE+1)
    if len(data)>MAX_ARCHIVE: raise HTTPException(413, "Project archive exceeds 50 MB.")
    if not data: raise HTTPException(400, "Project archive is empty.")
    staging=destination.with_name(destination.name+".staging-"+uuid.uuid4().hex); count=total=0
    try:
        staging.mkdir(parents=True, exist_ok=False)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos=z.infolist()
            if len(infos)>MAX_FILES: raise HTTPException(413, "Project contains too many entries.")
            for info in infos:
                if info.is_dir(): continue
                rel=safe_member(info.filename); mode=(info.external_attr>>16)&0xFFFF
                if mode and (mode&0o170000) not in (0,0o100000): raise HTTPException(400, "Archive contains a non-regular file.")
                if info.file_size<0 or info.file_size>MAX_EXPANDED: raise HTTPException(413, "A project file is too large.")
                total+=info.file_size
                if total>MAX_EXPANDED: raise HTTPException(413, "Expanded project exceeds 250 MB.")
                out=staging.joinpath(*rel.parts); out.parent.mkdir(parents=True, exist_ok=True); written=0
                with z.open(info) as src, out.open("xb") as dst:
                    while chunk:=src.read(1024*1024):
                        written+=len(chunk)
                        if written>info.file_size or written>MAX_EXPANDED: raise HTTPException(400, "Invalid archive entry size.")
                        dst.write(chunk)
                if written!=info.file_size: raise HTTPException(400, "Archive entry size mismatch.")
                count+=1
        if count==0: raise HTTPException(400, "Archive contains no project files.")
        if destination.exists():
            if any(destination.iterdir()): raise HTTPException(409, "Workspace already exists and is not empty.")
            destination.rmdir()
        staging.rename(destination); return {"file_count":count, "expanded_bytes":total}
    except zipfile.BadZipFile as e: raise HTTPException(400, "Uploaded file is not a valid ZIP archive.") from e
    except ValueError as e: raise HTTPException(400, str(e)) from e
    finally:
        if staging.exists(): shutil.rmtree(staging, ignore_errors=True)
