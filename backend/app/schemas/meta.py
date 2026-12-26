from pydantic import BaseModel


class EnumOption(BaseModel):
    value: str
    label: str


class FieldInfo(BaseModel):
    label: str
    enum: str | None = None  # key in MetaOut.enums, when the field is a fixed list


class MetaOut(BaseModel):
    enums: dict[str, list[EnumOption]]
    audit_tables: list[EnumOption] = []
    fields: dict[str, dict[str, FieldInfo]] = {}  # table -> column -> info
