from pydantic import BaseModel


class EnumOption(BaseModel):
    value: str
    label: str


class MetaOut(BaseModel):
    enums: dict[str, list[EnumOption]]
    audit_tables: list[EnumOption] = []
