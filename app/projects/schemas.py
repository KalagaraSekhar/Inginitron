from pydantic import BaseModel, Field
class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
class ProjectRename(BaseModel):
    name: str = Field(min_length=1, max_length=120)
