import io, zipfile, pytest
from fastapi import HTTPException, UploadFile
from app.projects.workspaces import safe_member, extract_project_zip
def test_rejects_traversal():
    with pytest.raises(ValueError): safe_member("../../outside.txt")
def test_rejects_windows_path():
    with pytest.raises(ValueError): safe_member("C:/outside.txt")
def test_rejects_secret():
    with pytest.raises(ValueError): safe_member("src/.env")
def test_rejects_node_modules():
    with pytest.raises(ValueError): safe_member("node_modules/pkg/a.js")
@pytest.mark.asyncio
async def test_extract_valid_zip(tmp_path):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z: z.writestr("repo/src/main.py","print('ok')\n")
    b.seek(0); result=await extract_project_zip(UploadFile(filename="repo.zip",file=b),tmp_path/"ws")
    assert result["file_count"]==1 and (tmp_path/"ws/repo/src/main.py").exists()
@pytest.mark.asyncio
async def test_reject_traversal_zip(tmp_path):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z: z.writestr("../escape.txt","bad")
    b.seek(0)
    with pytest.raises(HTTPException) as e: await extract_project_zip(UploadFile(filename="bad.zip",file=b),tmp_path/"ws")
    assert e.value.status_code==400
