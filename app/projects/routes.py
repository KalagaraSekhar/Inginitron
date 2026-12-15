from __future__ import annotations
import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.auth.database import get_db
from app.auth.dependencies import get_current_user
from app.projects.models import Project
from app.projects.schemas import ProjectCreate, ProjectRename
from app.projects.workspaces import extract_project_zip, project_workspace
router=APIRouter(prefix="/api/projects", tags=["projects"])
def owned(db, pid, uid):
    row=db.scalar(select(Project).where(Project.id==pid, Project.user_id==uid, Project.status=="active"))
    if row is None: raise HTTPException(404, "Project not found.")
    return row
def serialize(p, count=None): return {"id":p.id,"name":p.name,"description":p.description,"status":p.status,"created_at":p.created_at.isoformat(),"updated_at":p.updated_at.isoformat(),"file_count":count}
@router.get("")
def list_projects(db:Session=Depends(get_db), user=Depends(get_current_user)):
    rows=db.scalars(select(Project).where(Project.user_id==user.id,Project.status=="active").order_by(Project.updated_at.desc())).all(); return [serialize(x) for x in rows]
@router.post("",status_code=201)
def create_project(payload:ProjectCreate,db:Session=Depends(get_db),user=Depends(get_current_user)):
    name=payload.name.strip()
    if not name: raise HTTPException(422,"Project name cannot be blank.")
    p=Project(user_id=user.id,name=name,description=payload.description,workspace_key=str(uuid.uuid4())); db.add(p)
    try: db.commit()
    except IntegrityError as e: db.rollback(); raise HTTPException(409,"A project with this name already exists.") from e
    db.refresh(p); project_workspace(user.id,p.workspace_key).mkdir(parents=True,exist_ok=False); return serialize(p,0)
@router.post("/{project_id}/import")
async def import_project(project_id:str,archive:UploadFile=File(...),db:Session=Depends(get_db),user=Depends(get_current_user)):
    p=owned(db,project_id,user.id); dest=project_workspace(user.id,p.workspace_key)
    if dest.exists() and any(dest.iterdir()): raise HTTPException(409,"This project already contains files.")
    result=await extract_project_zip(archive,dest); p.updated_at=datetime.now(timezone.utc); db.commit(); return {"project":serialize(p,result["file_count"]),**result}
@router.get("/{project_id}")
def get_project(project_id:str,db:Session=Depends(get_db),user=Depends(get_current_user)): return serialize(owned(db,project_id,user.id))
@router.patch("/{project_id}")
def rename_project(project_id:str,payload:ProjectRename,db:Session=Depends(get_db),user=Depends(get_current_user)):
    p=owned(db,project_id,user.id); name=payload.name.strip()
    if not name: raise HTTPException(422,"Project name cannot be blank.")
    p.name=name; p.updated_at=datetime.now(timezone.utc)
    try: db.commit()
    except IntegrityError as e: db.rollback(); raise HTTPException(409,"A project with this name already exists.") from e
    return serialize(p)
@router.delete("/{project_id}",status_code=204)
def archive_project(project_id:str,db:Session=Depends(get_db),user=Depends(get_current_user)):
    p=owned(db,project_id,user.id); p.status="archived"; p.updated_at=datetime.now(timezone.utc); db.commit()
